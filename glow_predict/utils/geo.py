"""地理工具模块 — 坐标查询、格点偏移、距离计算。"""

import math


# GFS 格点分辨率（0.25°）
GFS_RESOLUTION = 0.25


def snap_to_grid(lat: float, lon: float, resolution: float = GFS_RESOLUTION) -> tuple[float, float]:
    """将任意经纬度对齐到 GFS 格点。"""
    lat_grid = round(lat / resolution) * resolution
    lon_grid = round(lon / resolution) * resolution
    # 修正浮点精度
    lat_grid = round(lat_grid, 4)
    lon_grid = round(lon_grid, 4)
    return lat_grid, lon_grid


def generate_grid_points(
    center_lat: float,
    center_lon: float,
    radius: float = GFS_RESOLUTION,
    size: int = 3,
) -> list[tuple[float, float]]:
    """
    生成中心点周围的格点列表。

    Args:
        center_lat: 中心纬度
        center_lon: 中心经度
        radius: 格点间距（度）
        size: 网格边长（3 = 3×3 = 9 个点）

    Returns:
        [(lat, lon), ...] 列表，从左上到右下排列

    Example:
        >>> pts = generate_grid_points(30.0, 120.0, 0.25, 3)
        >>> len(pts)
        9
        >>> pts[0]  # 左上角
        (30.25, 119.75)
        >>> pts[4]  # 中心
        (30.0, 120.0)
        >>> pts[8]  # 右下角
        (29.75, 120.25)
    """
    offset = (size - 1) // 2
    points = []
    for i in range(size):
        for j in range(size):
            lat = round(center_lat + (offset - i) * radius, 4)
            lon = round(center_lon + (j - offset) * radius, 4)
            points.append((lat, lon))
    return points


def grid_index(size: int, row: int, col: int) -> int:
    """3×3 网格中 (row, col) → 一维索引。"""
    return row * size + col


def grid_center_index(size: int) -> int:
    """网格中心点的索引。"""
    return (size * size) // 2


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    计算两点间的大圆距离（公里）。

    >>> round(haversine(30.0, 120.0, 30.25, 120.0), 1)
    27.8
    """
    r = 6371.0  # 地球半径 km
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def wind_speed(u: float, v: float) -> float:
    """U/V 风速分量 → 合成风速。"""
    return math.sqrt(u * u + v * v)


def wind_direction(u: float, v: float) -> float:
    """U/V → 风向角度（0=北，90=东，顺时针）。"""
    return (math.degrees(math.atan2(u, v)) + 180) % 360
