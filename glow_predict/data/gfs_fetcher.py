"""GFS 数据拉取 — 从 NOAA NOMADS filter API 下载原始 GRIB2。"""

import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional
import requests
import xarray as xr

logger = logging.getLogger(__name__)


# NOMADS filter API 变量名映射
# 参考 https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl
# NOMADS 对同一 level 参数只生效一次，不同 level 变量需分批下载
# 批次 1: surface 层变量（云量除外）+ 2m 层
# 批次 2: 10m 层变量（风场）
GFS_BATCHES = {
    "batch1": {
        "HDCDC": {"param": "var_HCDC", "level": "lev_high_cloud_layer"},
        "MCDC":  {"param": "var_MCDC", "level": "lev_middle_cloud_layer"},
        "LCDC":  {"param": "var_LCDC", "level": "lev_low_cloud_layer"},
        "PRES":  {"param": "var_PRES", "level": "lev_surface"},
        "APCP":  {"param": "var_APCP", "level": "lev_surface"},
        "RH":    {"param": "var_RH", "level": "lev_2_m_above_ground"},
        "VIS":   {"param": "var_VIS", "level": "lev_surface"},
    },
    "batch2": {
        "UGRD": {"param": "var_UGRD", "level": "lev_10_m_above_ground"},
        "VGRD": {"param": "var_VGRD", "level": "lev_10_m_above_ground"},
    },
}

# 兼容单次查询的映射
GFS_VAR_MAP = {}
for batch in GFS_BATCHES.values():
    GFS_VAR_MAP.update(batch)


def find_latest_gfs_run(
    base_url: str,
    max_age_hours: int = 12,
    cycle: str = "latest",
    now: Optional[datetime] = None,
) -> Optional[tuple[str, str]]:
    """
    查找最新可用的 GFS 运行周期。

    Args:
        now: 当前时间（测试注入用），None=datetime.now(timezone.utc)

    Returns:
        (run_date "YYYYMMDD", run_hour "00"/"06"/"12"/"18") 或 None
    """
    now = now if now is not None else datetime.now(timezone.utc)

    if cycle == "latest":
        candidates = ["18", "12", "06", "00"]
    else:
        # 指定周期，如 "12z" → "12"
        candidates = [cycle.replace("z", "").replace("Z", "")]

    # 最多往回看 3 天
    for days_back in range(4):
        check_date = now - timedelta(days=days_back)
        date_str = check_date.strftime("%Y%m%d")

        for hour in candidates:
            if days_back == 0:
                # 今天：检查这个周期是否太新（还没发布）
                run_time = check_date.replace(hour=int(hour), minute=0, second=0, tzinfo=timezone.utc)
                age = (now - run_time).total_seconds() / 3600
                if age < 0 or age > max_age_hours + 24:
                    # 还没发布或太旧（但今天的不过旧）
                    if age < 0:
                        continue

            # 检查是否可用（发 HEAD 请求）
            test_file = f"gfs.t{hour}z.pgrb2.0p25.f001"
            test_url = f"{base_url}"
            params = {
                "file": test_file,
                "dir": f"/gfs.{date_str}/{hour}/atmos",
                "lev_high_cloud_layer": "on",
                "var_HCDC": "on",
                "leftlon": "100", "rightlon": "130",
                "toplat": "40", "bottomlat": "20",
            }
            try:
                resp = requests.head(test_url, params=params, timeout=10, allow_redirects=True)
                if resp.status_code == 200:
                    # 计算周期年龄：偏旧时 warning，避免静默用旧数据预报
                    run_dt = check_date.replace(
                        hour=int(hour), minute=0, second=0, tzinfo=timezone.utc
                    )
                    age_hours = (now - run_dt).total_seconds() / 3600
                    if age_hours > max_age_hours:
                        logger.warning(
                            f"⚠️ 最新可用 GFS 周期 {date_str} {hour}z 已偏旧 "
                            f"{age_hours:.0f}h (>{max_age_hours}h)，预报精度可能下降"
                        )
                    logger.info(f"✅ 找到 GFS 运行周期: {date_str} {hour}z")
                    return date_str, hour
            except requests.RequestException:
                continue

    logger.error("❌ 未找到可用的 GFS 运行周期")
    return None


def build_download_params(
    variables: list[str],
    bounds: dict[str, float],
) -> dict[str, str]:
    """
    构建 NOMADS filter API 参数。

    Args:
        variables: GFS 变量名列表（如 ["HDCDC", "PRES"]）
        bounds: {"north", "south", "west", "east"}
    """
    params: dict[str, str] = {}
    for var in variables:
        vdef = GFS_VAR_MAP.get(var)
        if vdef:
            params[vdef["param"]] = "on"
            params[vdef["level"]] = "on"
        else:
            logger.warning(f"未知 GFS 变量: {var}")

    # 区域
    params["leftlon"] = str(int(bounds["west"]))
    params["rightlon"] = str(int(bounds["east"]))
    params["toplat"] = str(int(bounds["north"]))
    params["bottomlat"] = str(int(bounds["south"]))
    params["subregion"] = ""

    return params


# GRIB 解析后的变量名 → cfgrib shortName 映射
# 用于下载校验：检查 GRIB 是否含预期的关键变量
GFS_VALIDATE_VAR_MAP = {
    "HDCDC": "hcc",
    "MCDC": "mcc",
    "LCDC": "lcc",
    "PRES": "sp",
    "APCP": "tp",
    "RH": "r2",
    "VIS": "vis",
    "UGRD": "u10",
    "VGRD": "v10",
}


def validate_gfs_grib(grib_path: Path, gfs_variables: list[str]) -> bool:
    """
    校验下载的 GRIB2 文件是否含全部预期变量。

    防止残缺下载（HTTP 200 但 NOMADS 只返回部分变量，如只有 sp 没有 hcc）
    被当成有效缓存。下载完调用此函数，校验失败则删除文件。

    Args:
        grib_path: GRIB2 文件路径
        gfs_variables: 预期的 GFS 变量名列表（如 ["HDCDC", "MCDC", "LCDC"]）

    Returns:
        True 含全部预期变量 / False 缺失或无法解析
    """
    if not grib_path.exists():
        return False

    # 计算预期的 cfgrib 变量名
    expected = {GFS_VALIDATE_VAR_MAP[v] for v in gfs_variables if v in GFS_VALIDATE_VAR_MAP}
    if not expected:
        # 无预期变量要求，只要文件存在就算通过
        return True

    try:
        ds = xr.open_dataset(
            grib_path, engine="cfgrib",
            backend_kwargs={"indexpath": "", "errors": "ignore"},
        )
        actual = set(ds.data_vars.keys())
        ds.close()
        missing = expected - actual
        if missing:
            logger.warning(f"  ⚠️ GRIB 缺失变量: {missing} (文件 {grib_path.name})")
            return False
        return True
    except Exception as e:
        logger.warning(f"  ⚠️ GRIB 解析失败: {e} (文件 {grib_path.name})")
        return False


def download_gfs_grib(
    base_url: str,
    run_date: str,
    run_hour: str,
    forecast_hour: int,
    variables: list[str],
    bounds: dict[str, float],
    output_path: Path,
    timeout: int = 300,
) -> bool:
    """
    下载单个 GFS GRIB2 文件。

    Args:
        run_date: "20260726"
        run_hour: "00"
        forecast_hour: 5
        variables: 变量列表
        bounds: 区域边界
        output_path: 保存路径

    Returns:
        True 成功 / False 失败
    """
    filename = f"gfs.t{run_hour}z.pgrb2.0p25.f{forecast_hour:03d}"
    params = build_download_params(variables, bounds)
    params["file"] = filename
    params["dir"] = f"/gfs.{run_date}/{run_hour}/atmos"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 缓存检查：文件存在 + 含全部预期变量才算命中
    if output_path.exists() and output_path.stat().st_size > 1024:
        if validate_gfs_grib(output_path, variables):
            logger.info(f"  缓存命中: {output_path.name}")
            return True
        else:
            logger.warning(f"  缓存残缺（缺变量），重新下载: {output_path.name}")
            output_path.unlink()

    logger.info(f"  下载: {filename}")
    try:
        resp = requests.get(base_url, params=params, stream=True, timeout=timeout)
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                f.write(chunk)
        size_kb = output_path.stat().st_size / 1024
        # 下载后校验：防止 HTTP 200 但内容残缺
        if not validate_gfs_grib(output_path, variables):
            logger.error(f"  ❌ 下载残缺（缺变量）: {filename}")
            output_path.unlink()
            return False
        logger.info(f"  ✅ 已保存: {output_path.name} ({size_kb:.0f}KB)")
        return True
    except requests.RequestException as e:
        logger.error(f"  ❌ 下载失败: {filename}: {e}")
        if output_path.exists():
            output_path.unlink()
        return False


def download_gfs_all_vars(
    base_url: str,
    run_date: str,
    run_hour: str,
    forecast_hour: int,
    variables: list[str],
    bounds: dict[str, float],
    output_dir: Path,
    timeout: int = 300,
) -> dict[str, Path]:
    """
    分批下载 GFS 数据，返回 {变量名: 文件路径} 的映射。

    NOMADS 对同一 level 参数只生效一次，需要按 level 分批请求再合并。
    返回的是批次的合并文件路径列表（按批拆分）。

    Returns:
        {"batch1": Path, "batch2": Path, ...} 成功的批次
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}

    # 按批次分组
    batch_vars: dict[str, list[str]] = {}
    for var in variables:
        for batch_name, batch_map in GFS_BATCHES.items():
            if var in batch_map:
                batch_vars.setdefault(batch_name, []).append(var)
                break

    for batch_name, batch_var_list in batch_vars.items():
        out_path = output_dir / f"gfs_{run_date}_{run_hour}z_f{forecast_hour:03d}_{batch_name}.grib2"
        ok = download_gfs_grib(
            base_url, run_date, run_hour, forecast_hour,
            batch_var_list, bounds, out_path, timeout,
        )
        if ok:
            results[batch_name] = out_path

    # 完整性校验：所有请求的变量必须都被某个成功批次覆盖。
    # 批次部分失败时（如 batch1 云变量下载中断、batch2 风场成功），
    # 不能返回残缺结果让 caller 误判数据完整 → 下游算错分（比崩溃更危险）。
    covered = set()
    for batch_name in results:
        covered.update(batch_vars.get(batch_name, []))
    requested_known = {v for v in variables if v in GFS_VAR_MAP}
    missing = requested_known - covered
    if missing:
        logger.error(
            f"❌ 下载不完整，缺失变量: {sorted(missing)} → 视为整体失败，不返回残缺数据"
        )
        return {}

    return results
