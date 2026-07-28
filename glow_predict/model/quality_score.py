"""品质分模块 — 高云品质、中云品质、天边云距离。"""

import numpy as np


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
    # None 容错：parser 在 GRIB 缺云变量时返回 None，视为缺失（=0）
    if cloud_cover is None:
        return 0.0
    if cloud_cover <= 0 or cloud_cover >= 1:
        return 0.0
    if optimal_min <= cloud_cover <= optimal_max:
        return 1.0
    if cloud_cover < optimal_min:
        return cloud_cover / optimal_min
    # cloud_cover > optimal_max
    return (1.0 - cloud_cover) / (1.0 - optimal_max)


def compute_quality(
    hcc: float,
    mcc: float,
    hcc_2d,
    lat: float,
    lon: float,
    sun_azimuth: float,
    config: dict,
) -> dict:
    """
    计算品质分（高云 + 中云 + 天边云距离加权合成）。

    Args:
        hcc, mcc: 中心点高云/中云覆盖（0-1）
        hcc_2d: 2D 高云覆盖 DataArray（latitude/longitude 维度，0-1）
                来自 parser.parse_gfs_variables() 的返回，供 compute_boundary_distance 射线搜索
        lat, lon: 观测点坐标
        sun_azimuth: 太阳方位角（度，0-360），日落约 280-300°
        config: 完整 scoring 配置字典，含 "quality" 和 "boundary" 子树

    Returns:
        {"score": float, "hcc": float, "mcc": float, "boundary": float}

    >>> # 满云网格（hcc_2d 全 0.9）→ 天边云找不到晴空点 → boundary=0
    >>> import numpy as np, xarray as xr
    >>> lats = np.arange(25, 35.1, 0.25)
    >>> lons = np.arange(115, 125.1, 0.25)
    >>> da = xr.DataArray(np.full((len(lats), len(lons)), 0.9),
    ...                   coords=[("latitude", lats), ("longitude", lons)])
    >>> cfg = {"quality": {"hcc_weight": 0.4, "mcc_weight": 0.2,
    ...     "boundary_weight": 0.4, "hcc_optimal_min": 0.3, "hcc_optimal_max": 0.7,
    ...     "mcc_optimal_min": 0.1, "mcc_optimal_max": 0.4, "cloud_zero_threshold": 0.1},
    ...     "boundary": {"max_search_distance": 500, "search_step": 10,
    ...     "optimal_distance": 400, "cloud_zero_threshold": 0.1, "earth_radius": 6371}}
    >>> r = compute_quality(0.5, 0.25, da, 30.0, 120.0, 290.0, cfg)
    >>> 0.5 < r["score"] < 0.7  # hcc_s=1.0*0.4 + mcc_s=1.0*0.2 + boundary 0*0.4 = 0.6
    True
    """
    q = config["quality"]
    # None 容错：下载残缺时 parser 可能返回 None，统一归 0 避免 TypeError
    hcc = 0.0 if hcc is None else hcc
    mcc = 0.0 if mcc is None else mcc
    hcc_s = cloud_quality_score(hcc, q["hcc_optimal_min"], q["hcc_optimal_max"])
    mcc_s = cloud_quality_score(mcc, q["mcc_optimal_min"], q["mcc_optimal_max"])

    # 提前退出：头顶无高云 → 无霞光载体 → final=0，跳过 boundary 计算
    # 物理依据：霞光需要高云作为载体，头顶完全无高云则无霞光
    # (chromasky glow_index.py:133 if local_hcc < CLOUD_THRESHOLD: return final=0)
    cloud_zero_threshold = q.get("cloud_zero_threshold", 0.1)
    if hcc < cloud_zero_threshold:
        return {
            "score": 0.0,
            "hcc": hcc_s,
            "mcc": mcc_s,
            "boundary": 0.0,
            "boundary_distance": 0.0,
        }

    # 天边云距离（沿太阳方位角射线搜索第一个晴空点）
    bnd_result = compute_boundary_distance(
        hcc_2d, lat, lon, sun_azimuth, config["boundary"],
    )
    bnd_s = bnd_result["score"]
    bnd_dist = bnd_result["distance"]

    score = (
        hcc_s * q["hcc_weight"]
        + mcc_s * q["mcc_weight"]
        + bnd_s * q["boundary_weight"]
    )

    return {
        "score": max(0.0, min(1.0, score)),
        "hcc": hcc_s,
        "mcc": mcc_s,
        "boundary": bnd_s,
        "boundary_distance": bnd_dist,
    }


def _destination_point_vectorized(
    lat: float,
    lon: float,
    bearing_deg: float,
    distance_km: "np.ndarray",
    earth_radius_km: float,
) -> tuple["np.ndarray", "np.ndarray"]:
    """
    大圆距离公式矢量化版本：从起点沿 bearing_deg 方向走 distance_km 数组的终点坐标。

    Args:
        lat, lon: 起点经纬度（度）
        bearing_deg: 方位角（度，0=北，90=东，180=南，270=西）
        distance_km: 距离数组
        earth_radius_km: 地球半径

    Returns:
        (dest_lats, dest_lons) 数组

    参考 chromasky glow_index.py _calculate_destination_point_vectorized。
    """
    lat_rad = np.radians(lat)
    lon_rad = np.radians(lon)
    bearing_rad = np.radians(bearing_deg)

    angular_distances = distance_km / earth_radius_km
    dest_lat_rad = np.arcsin(
        np.sin(lat_rad) * np.cos(angular_distances)
        + np.cos(lat_rad) * np.sin(angular_distances) * np.cos(bearing_rad)
    )
    dest_lon_rad = lon_rad + np.arctan2(
        np.sin(bearing_rad) * np.sin(angular_distances) * np.cos(lat_rad),
        np.cos(angular_distances) - np.sin(lat_rad) * np.sin(dest_lat_rad),
    )
    return np.degrees(dest_lat_rad), np.degrees(dest_lon_rad)


def compute_boundary_distance(
    hcc_2d: "xr.DataArray",
    center_lat: float,
    center_lon: float,
    sun_azimuth: float,
    config: dict,
) -> dict:
    """
    沿太阳方位角射线搜索天边云距离。

    物理模型：日落时阳光从太阳方位角方向射来，霞光需要沿该方向有云缝
    （阳光从西方低云缝透出照亮高云）。距离越远 → 天边云越远 → 越有空间
    形成完整霞光。chromasky glow_index.py 移植。

    Args:
        hcc_2d: 2D 高云覆盖 DataArray（latitude/longitude 维度，0-1 范围）
        center_lat, center_lon: 观测点坐标
        sun_azimuth: 太阳方位角（度，0-360）
        config: boundary 配置字典
            - max_search_distance: 最大搜索距离 km
            - search_step: 搜索步长 km
            - optimal_distance: 最佳距离 km（满分线）
            - cloud_zero_threshold: 云量低于此值算晴空
            - earth_radius: 地球半径 km

    Returns:
        {"distance": float, "score": float}
        distance: 找到的第一个晴空点距离，未找到则 max_search_distance
        score: 距离→分数，optimal 处满分 1.0，max 处 0

    >>> # 全晴空网格 → 第一步就找到 → distance=10
    >>> import numpy as np, xarray as xr
    >>> lats = np.arange(25, 35.1, 0.25)
    >>> lons = np.arange(115, 125.1, 0.25)
    >>> da = xr.DataArray(np.zeros((len(lats), len(lons))),
    ...                   coords=[("latitude", lats), ("longitude", lons)])
    >>> r = compute_boundary_distance(da, 30.0, 120.0, 290.0,
    ...     {"max_search_distance": 500, "search_step": 10,
    ...      "optimal_distance": 400, "cloud_zero_threshold": 0.1,
    ...      "earth_radius": 6371})
    >>> r["distance"] == 10
    True
    """
    import xarray as xr  # 局部 import，避免 quality_score 顶层依赖 xr

    max_d = config["max_search_distance"]
    step = config["search_step"]
    optimal = config["optimal_distance"]
    threshold = config["cloud_zero_threshold"]
    R = config["earth_radius"]

    # 沿方位角生成射线上所有采样点
    num_steps = int(max_d / step)
    distances = np.linspace(step, max_d, num_steps)
    ray_lats, ray_lons = _destination_point_vectorized(
        center_lat, center_lon, sun_azimuth, distances, R,
    )

    # interp 沿射线采样 hcc_2d，出界算满云（fill_value=1.0）
    # 出界不假设晴空：单城市下载区域 ±5° ≈ 555km，射线可能出界到
    # 未知区域（陆地/海洋无法预判），保守算满云避免虚高 boundary_distance
    try:
        ray_hcc = hcc_2d.interp(
            latitude=xr.DataArray(ray_lats, dims="distance"),
            longitude=xr.DataArray(ray_lons, dims="distance"),
            method="linear",
            kwargs={"fill_value": 1.0},
        ).values
    except Exception:
        # interp 失败时保守返回 max（不给虚高）
        return {"distance": max_d, "score": 0.0}

    # 找第一个 < threshold 的点
    clear_indices = np.where(ray_hcc < threshold)[0]
    if clear_indices.size > 0:
        distance = float(distances[clear_indices[0]])
    else:
        distance = max_d

    # 距离 → 分数
    # distance <= optimal: 线性升 distance/optimal
    # distance >= max: 0
    # 中间: 线性降 1 - (distance-optimal)/(max-optimal)
    if distance >= max_d:
        score = 0.0
    elif distance <= optimal:
        score = distance / optimal if optimal > 0 else 0.0
    else:
        score = 1.0 - (distance - optimal) / (max_d - optimal)

    return {
        "distance": distance,
        "score": max(0.0, min(1.0, score)),
    }
