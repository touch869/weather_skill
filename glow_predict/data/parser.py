"""GRIB2 解析模块 — 从 GRIB2 文件提取目标格点变量。"""

import logging
from pathlib import Path
from typing import Optional
import numpy as np
import xarray as xr

logger = logging.getLogger(__name__)


def open_grib(grib_path: Path) -> xr.Dataset:
    """
    打开 GRIB2 文件，返回 xarray Dataset。
    使用 cfgrib 引擎，只读取第一个时间步。
    """
    ds = xr.open_dataset(
        grib_path,
        engine="cfgrib",
        backend_kwargs={
            "indexpath": "",  # 不写索引文件
            "errors": "ignore",
        },
    )
    return ds


def extract_point_value(
    ds: xr.Dataset,
    lat: float,
    lon: float,
    var_name: str,
) -> Optional[float]:
    """
    从 Dataset 中提取最近格点的变量值。

    Args:
        ds: xarray Dataset
        lat, lon: 目标坐标
        var_name: 变量名（如 "hcc", "pres", "u10" 等）

    Returns:
        float 或 None
    """
    if var_name not in ds:
        # 尝试模糊匹配
        candidates = [v for v in ds.data_vars if var_name.lower() in v.lower()]
        if candidates:
            var_name = candidates[0]
        else:
            return None

    da = ds[var_name]
    # 找最近的格点
    if "latitude" in da.dims:
        lat_idx = int(np.argmin(np.abs(da.latitude.values - lat)))
        lon_idx = int(np.argmin(np.abs(da.longitude.values - lon)))
        val = float(da.isel(latitude=lat_idx, longitude=lon_idx).values)
    elif "lat" in da.dims:
        lat_idx = int(np.argmin(np.abs(da.lat.values - lat)))
        lon_idx = int(np.argmin(np.abs(da.lon.values - lon)))
        val = float(da.isel(lat=lat_idx, lon=lon_idx).values)
    else:
        val = float(da.values)

    if np.isnan(val) or np.isinf(val):
        return None
    return val


def extract_grid_values(
    ds: xr.Dataset,
    grid_points: list[tuple[float, float]],
    var_name: str,
) -> list[float]:
    """
    从 Dataset 中提取多个格点的变量值。

    Args:
        grid_points: [(lat, lon), ...]
        var_name: 变量名

    Returns:
        [val, val, ...] 长度 == len(grid_points)
    """
    values = []
    for lat, lon in grid_points:
        v = extract_point_value(ds, lat, lon, var_name)
        values.append(v if v is not None else 0.0)
    return values


def parse_gfs_variables(
    grib_path: Path | list[Path],
    center_lat: float,
    center_lon: float,
    grid_points: list[tuple[float, float]],
) -> dict:
    """
    从 GFS GRIB2 文件中解析全部需要的变量。

    Args:
        grib_path: GRIB2 文件路径
        center_lat, center_lon: 目标中心坐标
        grid_points: 3×3（或 NxN）格点列表

    Returns:
        {
            "hcc": float, "mcc": float, "lcc": float,
            "surface_pressure": float,
            "wind_u": float, "wind_v": float, "wind_speed": float,
            "precipitation": float,
            "humidity": float, "visibility": float,
            "hcc_grid": [float], "mcc_grid": [float], "lcc_grid": [float],
        }
    """
    # 支持多文件（分批下载合并）
    if isinstance(grib_path, (list, tuple)):
        datasets = []
        for p in grib_path:
            if p.exists() and p.stat().st_size > 1024:
                datasets.append(open_grib(p))
        if not datasets:
            return {}
        ds = xr.merge(datasets, compat="override")
        for d in datasets:
            d.close()
    else:
        if not grib_path.exists():
            return {}
        ds = open_grib(grib_path)

    available_vars = list(ds.data_vars)

    # 变量名映射（GFS cfgrib 实际命名）
    # cfgrib 将 GRIB shortName 映射为: hcc, mcc, lcc, sp, u10, v10, tp, r2, vis
    # GFS sp 单位为 Pa，需转 hPa
    var_aliases = {
        "hcc": ["hcc"],
        "mcc": ["mcc"],
        "lcc": ["lcc"],
        "surface_pressure": ["sp", "pres"],
        "wind_u": ["u10"],
        "wind_v": ["v10"],
        "precipitation": ["tp"],
        "humidity": ["r2"],
        "visibility": ["vis"],
    }

    # 云量在 GFS 里是百分比(0-100)，需要转为 0-1
    CLOUD_VARS = {"hcc", "mcc", "lcc"}
    # GFS sp 单位为 Pa，需转 hPa
    PA_VARS = {"surface_pressure"}

    def find_var(names):
        for name in names:
            for av in available_vars:
                if name.lower() == av.lower():
                    return av
        return names[0]  # 回退到第一个

    result = {}
    var_map = {k: find_var(v) for k, v in var_aliases.items()}

    # 提取中心点值
    for key, var_name in var_map.items():
        val = extract_point_value(ds, center_lat, center_lon, var_name)
        # 云量百分比 → 0-1
        if key in CLOUD_VARS and val is not None:
            val = val / 100.0
        # 气压 Pa → hPa
        if key in PA_VARS and val is not None:
            val = val / 100.0
        result[key] = val

    # 计算合成风速
    if result.get("wind_u") is not None and result.get("wind_v") is not None:
        result["wind_speed"] = float(np.sqrt(result["wind_u"]**2 + result["wind_v"]**2))
    else:
        result["wind_speed"] = None

    # 提取 3×3 格点云量（百分比 → 0-1）
    for key in ["hcc", "mcc", "lcc"]:
        var_name = var_map[key]
        raw = extract_grid_values(ds, grid_points, var_name)
        result[f"{key}_grid"] = [v / 100.0 for v in raw]

    # 提取 2D 高云网格（供 4b.3 天边云射线搜索用）
    # 返回整个下载区域的 hcc DataArray，0-1 范围
    # interp 的 fill_value 由 compute_boundary_distance 在 4b.3 处理
    hcc_var_name = var_map["hcc"]
    if hcc_var_name in ds:
        hcc_2d = ds[hcc_var_name].copy()
        # 归一化到 0-1（GFS 原始 0-100）
        hcc_2d = hcc_2d / 100.0
        result["hcc_2d"] = hcc_2d
    else:
        result["hcc_2d"] = None

    ds.close()

    logger.info(f"  GFS 变量解析完成: {available_vars}")
    return result


def parse_cams_aod(
    cams_path: Path,
    center_lat: float,
    center_lon: float,
    target_hour_utc: int,
) -> Optional[float]:
    """
    从 CAMS NetCDF 文件中提取 AOD 550nm。

    Args:
        cams_path: CAMS NetCDF 文件路径
        center_lat, center_lon: 目标坐标
        target_hour_utc: 目标 UTC 小时

    Returns:
        AOD 值 或 None
    """
    if not cams_path.exists():
        return None

    ds = xr.open_dataset(cams_path)

    # 找 AOD 变量
    aod_var = None
    for v in ds.data_vars:
        if "aod" in v.lower():
            aod_var = v
            break
    if aod_var is None:
        ds.close()
        return None

    da = ds[aod_var]

    # squeeze forecast_reference_time (长度 1)
    if 'forecast_reference_time' in da.dims:
        da = da.squeeze('forecast_reference_time')

    # 找时间维度
    time_dim = None
    for dim in da.dims:
        if dim in ('forecast_period', 'step', 'time', 'leadtime'):
            time_dim = dim
            break

    lat_name = "latitude" if "latitude" in da.dims else ("lat" if "lat" in da.dims else None)
    lon_name = "longitude" if "longitude" in da.dims else ("lon" if "lon" in da.dims else None)

    if lat_name is None or lon_name is None:
        ds.close()
        return None

    lat_idx = int(np.argmin(np.abs(da[lat_name].values - center_lat)))
    lon_idx = int(np.argmin(np.abs(da[lon_name].values - center_lon)))

    if time_dim and len(da[time_dim]) > 1:
        # forecast_period 是 timedelta，转为小时
        periods = da[time_dim].values
        if hasattr(periods[0], 'total_seconds'):
            hours = [p.total_seconds() / 3600 for p in periods]
        else:
            hours = [int(str(p).split(':')[0]) if ':' in str(p) else 0 for p in periods]
        time_idx = int(np.argmin(np.abs(np.array(hours) - target_hour_utc)))
        result = da.isel({lat_name: lat_idx, lon_name: lon_idx, time_dim: time_idx})
    else:
        result = da.isel({lat_name: lat_idx, lon_name: lon_idx})
        if time_dim:
            result = result.isel({time_dim: 0})

    val = float(result.values)
    ds.close()

    if np.isnan(val) or np.isinf(val):
        return None
    return val
