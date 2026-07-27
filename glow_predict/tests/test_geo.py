"""地理工具模块测试。"""

import math
import pytest
from utils.geo import (
    snap_to_grid,
    generate_grid_points,
    grid_index,
    grid_center_index,
    haversine,
    wind_speed,
    wind_direction,
)


class TestSnapToGrid:
    def test_exact_grid_point(self):
        """精确在格点上的坐标不变。"""
        lat, lon = snap_to_grid(30.0, 120.0)
        assert lat == 30.0
        assert lon == 120.0

    def test_off_grid_point(self):
        """偏离格点的坐标对齐到最近的格点。"""
        lat, lon = snap_to_grid(30.12, 120.13)
        assert lat == 30.0   # 30.12 四舍五入到 30.0
        assert lon == 120.25  # 120.13 四舍五入到 120.25

    def test_off_grid_round_up(self):
        lat, lon = snap_to_grid(30.13, 120.13)
        assert lat == 30.25  # 30.13 四舍五入到 30.25
        assert lon == 120.25


class TestGenerateGridPoints:
    def test_3x3_grid_size(self):
        pts = generate_grid_points(30.0, 120.0)
        assert len(pts) == 9

    def test_3x3_grid_center(self):
        pts = generate_grid_points(30.0, 120.0)
        assert pts[4] == (30.0, 120.0)  # 中心点

    def test_3x3_grid_corners(self):
        pts = generate_grid_points(30.0, 120.0)
        assert pts[0] == (30.25, 119.75)  # 左上
        assert pts[2] == (30.25, 120.25)  # 右上
        assert pts[6] == (29.75, 119.75)  # 左下
        assert pts[8] == (29.75, 120.25)  # 右下

    def test_5x5_grid(self):
        pts = generate_grid_points(30.0, 120.0, size=5)
        assert len(pts) == 25
        assert pts[12] == (30.0, 120.0)  # 中心

    def test_custom_radius(self):
        pts = generate_grid_points(30.0, 120.0, radius=0.5)
        assert pts[0] == (30.5, 119.5)
        assert pts[4] == (30.0, 120.0)


class TestGridIndex:
    def test_center_of_3x3(self):
        assert grid_center_index(3) == 4

    def test_center_of_5x5(self):
        assert grid_center_index(5) == 12

    def test_rc_to_index(self):
        assert grid_index(3, 0, 0) == 0
        assert grid_index(3, 0, 2) == 2
        assert grid_index(3, 2, 0) == 6
        assert grid_index(3, 2, 2) == 8
        assert grid_index(3, 1, 1) == 4


class TestHaversine:
    def test_zero_distance(self):
        assert haversine(30.0, 120.0, 30.0, 120.0) == 0.0

    def test_known_distance(self):
        # 杭州到上海约 170km
        d = haversine(30.27, 120.16, 31.23, 121.47)
        assert 150 < d < 200

    def test_one_degree_lat(self):
        # 纬度 1° ≈ 111km
        d = haversine(30.0, 120.0, 31.0, 120.0)
        assert 100 < d < 120

    def test_one_grid_point(self):
        # GFS 0.25° 格点间距 ≈ 27.8km
        d = haversine(30.0, 120.0, 30.25, 120.0)
        assert 25 < d < 30


class TestWind:
    def test_calm_wind(self):
        assert wind_speed(0, 0) == 0.0

    def test_pure_north(self):
        s = wind_speed(0, 10)
        assert abs(s - 10.0) < 0.01

    def test_45_degrees(self):
        s = wind_speed(5, 5)
        assert abs(s - math.sqrt(50)) < 0.01

    def test_direction_north(self):
        # V=-10, U=0 → 从南向北吹 → 风向 0°（北风）
        d = wind_direction(0, -10)
        assert abs(d - 0) < 1 or abs(d - 360) < 1

    def test_direction_east(self):
        # U=-10, V=0 → 从西向东吹 → 风向 90°（东风）
        d = wind_direction(-10, 0)
        assert abs(d - 90) < 1
