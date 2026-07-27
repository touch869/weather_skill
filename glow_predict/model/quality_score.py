"""品质分模块 — 高云品质、中云品质、天边云距离。"""

import logging
import math

import numpy as np
import xarray as xr

logger = logging.getLogger(__name__)


def cloud_quality_score(
    cloud_cover: float,
    optimal_min: float = 0.30,
    optimal_max: float = 0.70,
) -> float:
    """
    云量品质评分：在 [optimal_min, optimal_max] 区间得分最高，
    两侧线性衰减，0 和 1 时为 0。

    >>> cloud_quality_score(0.0)
    0.0
    >>> cloud_quality_score(0.5)
    1.0
    >>> cloud_quality_score(1.0)
    0.0
    """
    if cloud_cover <= 0 or cloud_cover >= 1:
        return 0.0
    if optimal_min <= cloud_cover <= optimal_max:
        return 1.0
    if cloud_cover < optimal_min:
        return cloud_cover / optimal_min
    # cloud_cover > optimal_max
    return (1.0 - cloud_cover) / (1.0 - optimal_max)


def compute_boundary_distance(
    hcc_2d: xr.DataArray,
    center_lat: float,
    center_lon: float,
    sun_azimuth: float,
    config: dict,
) -> tuple[float, float]:
    """
    沿太阳方位角方向搜索天边云缝距离。

    每 search_step km 采样一次，从 2D 高云网格插值取值，
    找到第一个高云 < cloud_zero_threshold 的点。

    Args:
        hcc_2d: 高云覆盖 2D DataArray (latitude, longitude)
        center_lat, center_lon: 观测点坐标
        sun_azimuth: 太阳方位角（度）0=北 90=东
        config: scoring.boundary 配置

    Returns:
        (distance_km, boundary_score)
        - distance_km: 到最近云缝的距离，>max 表示没找到
        - boundary_score: 0-1 分数

    >>> # 全满云 → 找不到边界
    >>> import xarray as xr
    >>> da = xr.DataArray(np.ones((5, 5)), coords=[np.linspace(30, 31, 5), np.linspace(120, 121, 5)], dims=['latitude', 'longitude'])
    >>> dist, score = compute_boundary_distance(da, 30.5, 120.5, 290, {'max_search_distance': 100, 'search_step': 10, 'cloud_zero_threshold': 0.1, 'optimal_distance': 30, 'earth_radius': 6371})
    >>> score
    0.0
    """
    max_dist = config["max_search_distance"]
    step = config["search_step"]
    threshold = config["cloud_zero_threshold"]
    optimal = config["optimal_distance"]
    r = config["earth_radius"]

    n_steps = int(max_dist / step)
    distances = np.linspace(step, max_dist, n_steps)

    # 大圆距离公式：沿方位角生成采样点坐标
    lat_rad = math.radians(center_lat)
    lon_rad = math.radians(center_lon)
    bearing_rad = math.radians(sun_azimuth)
    angular = distances / r

    dest_lat = np.degrees(np.arcsin(
        np.sin(lat_rad) * np.cos(angular) +
        np.cos(lat_rad) * np.sin(angular) * np.cos(bearing_rad)
    ))
    dest_lon = np.degrees(lon_rad + np.arctan2(
        np.sin(bearing_rad) * np.sin(angular) * np.cos(lat_rad),
        np.cos(angular) - np.sin(lat_rad) * np.sin(np.radians(dest_lat))
    ))

    # 从 2D 网格插值取高云值
    try:
        ray_hcc = hcc_2d.interp(
            latitude=xr.DataArray(dest_lat, dims="distance"),
            longitude=xr.DataArray(dest_lon, dims="distance"),
            method="linear",
            kwargs={"fill_value": 1.0},  # 超出网格范围认为满云
        ).values
    except Exception:
        logger.debug("boundary interpolation failed, assuming all clouds")
        return max_dist, 0.0

    # 找第一个 < threshold 的点
    clear_indices = np.where(ray_hcc < threshold)[0]
    if clear_indices.size > 0:
        distance = float(distances[clear_indices[0]])
    else:
        distance = max_dist

    # 距离 → 分数
    if distance <= optimal:
        score = distance / optimal if optimal > 0 else 1.0
    elif distance >= max_dist:
        score = 0.0
    else:
        score = 1.0 - (distance - optimal) / (max_dist - optimal)

    score = max(0.0, min(1.0, score))
    return distance, score


def compute_quality(
    hcc: float,
    mcc: float,
    hcc_2d: xr.DataArray | None,
    center_lat: float,
    center_lon: float,
    sun_azimuth: float,
    config: dict,
) -> dict:
    """
    计算品质分（高云 + 中云 + 天边云距离 加权合成）。

    Args:
        hcc, mcc: 中心点高云/中云覆盖
        hcc_2d: 高云 2D DataArray（用于方向搜索），None 时降级为 0
        center_lat, center_lon: 观测点坐标
        sun_azimuth: 太阳方位角
        config: scoring 配置字典（含 quality + boundary 段）

    Returns:
        {"score": float, "hcc": float, "mcc": float, "boundary": float,
         "boundary_distance": float, "boundary_azimuth": float}
    """
    q = config.get("quality", config)
    bcfg = config.get("boundary", {})

    hcc_s = cloud_quality_score(hcc, q["hcc_optimal_min"], q["hcc_optimal_max"])
    mcc_s = cloud_quality_score(mcc, q["mcc_optimal_min"], q["mcc_optimal_max"])

    # 天边云距离搜索
    if hcc_2d is not None and bcfg:
        boundary_dist, boundary_s = compute_boundary_distance(
            hcc_2d, center_lat, center_lon, sun_azimuth, bcfg,
        )
    else:
        boundary_dist, boundary_s = 0.0, 0.0

    score = (
        hcc_s * q["hcc_weight"]
        + mcc_s * q["mcc_weight"]
        + boundary_s * q["boundary_weight"]
    )

    return {
        "score": max(0.0, min(1.0, score)),
        "hcc": hcc_s,
        "mcc": mcc_s,
        "boundary": boundary_s,
        "boundary_distance": boundary_dist,
        "boundary_azimuth": sun_azimuth,
    }
