"""CAMS 数据拉取 — 从 CDS API 下载 AOD 550nm 气溶胶数据。"""

import logging
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional
import os

logger = logging.getLogger(__name__)


CDSAPIRC_PATH = os.path.expanduser("~/.cdsapirc")


def ensure_cds_config(api_key: str | None = None) -> bool:
    """检查/创建 CDS API 配置。"""
    if os.path.exists(CDSAPIRC_PATH):
        return True
    if api_key:
        with open(CDSAPIRC_PATH, "w") as f:
            f.write("url: https://ads.atmosphere.copernicus.eu/api\n")
            f.write(f"key: {api_key}\n")
        logger.info(f"已创建 CDS 配置: {CDSAPIRC_PATH}")
        return True
    logger.warning("未找到 ~/.cdsapirc，CAMS 数据不可用")
    return False


def download_cams_aod(
    target_date: str,
    output_path: Path,
    forecast_hours: list[int] | None = None,
    dataset: str = "cams-global-atmospheric-composition-forecasts",
    timeout: int = 300,
) -> bool:
    """
    下载 CAMS AOD 550nm 数据。

    Args:
        target_date: "2026-07-27"
        output_path: 保存路径（解压后的 .nc）
        forecast_hours: 需要的预报时效列表，如 [6, 12, 18, 24]。None 则默认 [0, 6, 12, 18, 24]
        dataset: CDS 数据集名
        timeout: 超时秒数

    Returns:
        True 成功 / False 失败
    """
    try:
        import cdsapi
    except ImportError:
        logger.error("cdsapi 未安装")
        return False

    if not ensure_cds_config():
        return False

    if forecast_hours is None:
        forecast_hours = [0, 6, 12, 18, 24]

    # 推断最近的 CAMS 运行周期（00z 或 12z）
    now = datetime.now(timezone.utc)
    dt_target = datetime.strptime(target_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)

    # CAMS 每天 00z 和 12z 运行，发布延迟约 7-9 小时
    # 找最近的可用运行
    run_candidates = [
        (dt_target.replace(hour=12, minute=0, second=0, microsecond=0), "12:00"),
        (dt_target.replace(hour=0, minute=0, second=0, microsecond=0), "00:00"),
        (dt_target.replace(hour=12) - timedelta(days=1), "12:00"),
        (dt_target.replace(hour=0) - timedelta(days=1), "00:00"),
    ]
    run_time = None
    run_time_str = None
    safe_margin = timedelta(hours=7)
    for rt, ts in run_candidates:
        if now - rt >= safe_margin:
            run_time = rt
            run_time_str = ts
            break
    if run_time is None:
        logger.error("没有找到足够旧的 CAMS 运行周期")
        return False

    run_date_str = run_time.strftime("%Y-%m-%d")
    leadtime_hours = [str(h) for h in forecast_hours]

    # CDS 请求参数
    # 关键：不传 area 参数，CDS API 不接受 area + netcdf_zip 组合
    request = {
        "date": run_date_str,
        "time": run_time_str,
        "format": "netcdf_zip",
        "variable": ["total_aerosol_optical_depth_550nm"],
        "leadtime_hour": leadtime_hours,
        "type": "forecast",
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp")

    # 缓存检查
    if output_path.exists() and output_path.stat().st_size > 1024:
        logger.info(f"  CAMS 缓存命中: {output_path.name}")
        return True

    logger.info(f"  下载 CAMS AOD: {run_date_str} {run_time_str}, 预报时效 {leadtime_hours}")
    try:
        client = cdsapi.Client(quiet=True, timeout=timeout)
        client.retrieve(dataset, request, str(temp_path))

        # netcdf_zip 返回的是 ZIP 包，需要解压
        if zipfile.is_zipfile(temp_path):
            logger.info("  检测到 ZIP 包，正在解压...")
            with zipfile.ZipFile(temp_path, "r") as zf:
                nc_files = [n for n in zf.namelist() if n.endswith(".nc")]
                if nc_files:
                    zf.extract(nc_files[0], output_path.parent)
                    (output_path.parent / nc_files[0]).rename(output_path)
                else:
                    logger.error("ZIP 内未找到 .nc 文件")
                    return False
        else:
            temp_path.rename(output_path)

        size_mb = output_path.stat().st_size / 1024 / 1024
        logger.info(f"  CAMS 已保存: {output_path.name} ({size_mb:.1f}MB)")
        return True
    except Exception as e:
        logger.error(f"  CAMS 下载失败: {e}")
        return False
    finally:
        if temp_path.exists():
            temp_path.unlink()
