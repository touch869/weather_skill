"""品质分模块测试。"""

import math
import numpy as np
import pytest
import xarray as xr
from model.quality_score import cloud_quality_score, compute_boundary_distance, compute_quality


QUALITY_CONFIG = {
    "quality": {
        "hcc_weight": 0.30,
        "mcc_weight": 0.20,
        "boundary_weight": 0.50,
        "hcc_optimal_min": 0.30,
        "hcc_optimal_max": 0.70,
        "mcc_optimal_min": 0.10,
        "mcc_optimal_max": 0.40,
    },
    "boundary": {
        "max_search_distance": 200,
        "search_step": 5,
        "cloud_zero_threshold": 0.1,
        "optimal_distance": 30,
        "earth_radius": 6371,
    },
}

BOUNDARY_CONFIG = QUALITY_CONFIG["boundary"]


def _make_hcc_2d(n=9, value=0.5):
    """创建简单的 2D 高云 DataArray 覆盖 ±1° 区域。"""
    lats = np.linspace(29.5, 31.5, n)
    lons = np.linspace(119.5, 121.5, n)
    return xr.DataArray(
        np.full((n, n), value),
        coords={"latitude": lats, "longitude": lons},
        dims=["latitude", "longitude"],
    )


class TestCloudQualityScore:
    def test_zero(self):
        assert cloud_quality_score(0.0) == 0.0

    def test_one(self):
        assert cloud_quality_score(1.0) == 0.0

    def test_optimal_midpoint(self):
        assert cloud_quality_score(0.5) == 1.0

    def test_optimal_min_boundary(self):
        assert cloud_quality_score(0.30) == 1.0

    def test_optimal_max_boundary(self):
        assert cloud_quality_score(0.70) == 1.0

    def test_below_optimal(self):
        score = cloud_quality_score(0.15)
        assert abs(score - 0.5) < 0.01

    def test_above_optimal(self):
        score = cloud_quality_score(0.85)
        assert abs(score - 0.5) < 0.01


class TestBoundaryDistance:
    def test_full_cloud(self):
        """全满云 → 找不到边界 → 距离=max, 分数=0。"""
        da = _make_hcc_2d(value=1.0)
        dist, score = compute_boundary_distance(da, 30.5, 120.5, 290, BOUNDARY_CONFIG)
        assert dist >= BOUNDARY_CONFIG["max_search_distance"]
        assert score == 0.0

    def test_clear_sky(self):
        """全晴空 → 距离很小但分数不高（无云=无散射物质）。"""
        da = _make_hcc_2d(value=0.0)
        dist, score = compute_boundary_distance(da, 30.5, 120.5, 290, BOUNDARY_CONFIG)
        assert dist <= BOUNDARY_CONFIG["search_step"] * 2
        # 无云时距离≈0，分数=0/optimal=0
        assert score <= 0.2

    def test_boundary_far(self):
        """云缝在 ~100km 外 → 分数低。"""
        n = 100
        lats = np.linspace(29.0, 32.0, n)
        lons = np.linspace(119.0, 122.0, n)
        arr = np.full((n, n), 1.0)
        clear_lon = 119.5  # 约 90km 西
        for j in range(n):
            if lons[j] < clear_lon:
                arr[:, j] = 0.0
        da = xr.DataArray(arr, coords={"latitude": lats, "longitude": lons}, dims=["latitude", "longitude"])
        dist, score = compute_boundary_distance(da, 30.5, 120.5, 270, BOUNDARY_CONFIG)
        assert 50 < dist < 150
        assert 0 < score < 0.8

    def test_boundary_at_optimal(self):
        """云缝在 ~30km 处 → 接近满分。"""
        n = 100
        lats = np.linspace(29.0, 32.0, n)
        lons = np.linspace(119.0, 122.0, n)
        arr = np.full((n, n), 1.0)
        # 中心 120.5, 向西 30km ≈ 0.3° 经度 (cos30°)
        clear_lon = 120.2
        for j in range(n):
            if lons[j] < clear_lon:
                arr[:, j] = 0.0
        da = xr.DataArray(arr, coords={"latitude": lats, "longitude": lons}, dims=["latitude", "longitude"])
        dist, score = compute_boundary_distance(da, 30.5, 120.5, 270, BOUNDARY_CONFIG)
        assert 20 < dist < 60
        assert score > 0.5

    def test_output_bounded(self):
        """分数一定在 [0, 1]。"""
        da = _make_hcc_2d(value=0.7)
        _, score = compute_boundary_distance(da, 30.5, 120.5, 0, BOUNDARY_CONFIG)
        assert 0.0 <= score <= 1.0

    def test_no_2d_data(self):
        """hcc_2d=None 时降级。"""
        result = compute_quality(
            0.5, 0.25, None, 30.5, 120.5, 290, QUALITY_CONFIG,
        )
        assert result["boundary"] == 0.0
        assert result["boundary_distance"] == 0.0


class TestComputeQuality:
    def test_perfect_conditions(self):
        """理想条件 → 高分。"""
        da = _make_hcc_2d(value=0.0)  # 天边晴空
        result = compute_quality(0.5, 0.25, da, 30.5, 120.5, 290, QUALITY_CONFIG)
        assert result["score"] > 0.5

    def test_zero_clouds(self):
        """无云 → 品质低（高云0分）。"""
        da = _make_hcc_2d(value=0.0)
        result = compute_quality(0.0, 0.0, da, 30.5, 120.5, 290, QUALITY_CONFIG)
        assert result["score"] < 0.3

    def test_all_clouds_no_gap(self):
        """满云且无云缝 → 很低。"""
        da = _make_hcc_2d(value=1.0)
        result = compute_quality(1.0, 1.0, da, 30.5, 120.5, 290, QUALITY_CONFIG)
        assert result["score"] < 0.2

    def test_result_structure(self):
        da = _make_hcc_2d(value=0.5)
        result = compute_quality(0.5, 0.2, da, 30.5, 120.5, 290, QUALITY_CONFIG)
        assert "score" in result
        assert "hcc" in result
        assert "mcc" in result
        assert "boundary" in result
        assert "boundary_distance" in result
        assert "boundary_azimuth" in result

    def test_weights_sum(self):
        """权重之和应为 1.0。"""
        q = QUALITY_CONFIG["quality"]
        assert abs(q["hcc_weight"] + q["mcc_weight"] + q["boundary_weight"] - 1.0) < 0.01
