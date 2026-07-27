"""品质分模块测试。"""

import pytest
from model.quality_score import cloud_quality_score, boundary_score, compute_quality


QUALITY_CONFIG = {
    "hcc_weight": 0.40,
    "mcc_weight": 0.20,
    "boundary_weight": 0.40,
    "hcc_optimal_min": 0.30,
    "hcc_optimal_max": 0.70,
    "mcc_optimal_min": 0.10,
    "mcc_optimal_max": 0.40,
    "gaussian_sigma": 1.0,
}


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
        # 0.15 在 [0, 0.30] 区间 → 0.15/0.30 = 0.5
        score = cloud_quality_score(0.15)
        assert abs(score - 0.5) < 0.01

    def test_above_optimal(self):
        # 0.85 在 [0.70, 1.0] 区间 → (1-0.85)/(1-0.70) = 0.5
        score = cloud_quality_score(0.85)
        assert abs(score - 0.5) < 0.01


class TestBoundaryScore:
    def test_uniform_low(self):
        """均匀云量 → 梯度 0 → 低分。"""
        s = boundary_score([0.1] * 9)
        assert s < 0.1

    def test_uniform_high(self):
        s = boundary_score([0.9] * 9)
        assert s < 0.1

    def test_center_peak(self):
        """中心高周围低 → 高梯度 → 有一定分数。"""
        grid = [0.1, 0.1, 0.1, 0.1, 0.9, 0.1, 0.1, 0.1, 0.1]
        s = boundary_score(grid)
        assert s > 0.05  # 高斯平滑后梯度变小，但仍应 > 均匀分布

    def test_gradient(self):
        """线性渐变 → 中等梯度。"""
        grid = [0.1, 0.3, 0.5, 0.2, 0.4, 0.6, 0.3, 0.5, 0.7]
        s = boundary_score(grid)
        assert 0.0 < s < 1.0

    def test_output_bounded(self):
        """输出一定在 [0, 1]。"""
        for val in [0.0, 0.5, 1.0]:
            s = boundary_score([val] * 9)
            assert 0.0 <= s <= 1.0


class TestComputeQuality:
    def test_perfect_conditions(self):
        """高云 50% + 中云 25% + 有边界梯度 → 高分。"""
        grid = [0.1, 0.3, 0.1, 0.3, 0.5, 0.3, 0.1, 0.3, 0.1]
        result = compute_quality(0.5, 0.25, grid, grid, QUALITY_CONFIG)
        assert result["score"] > 0.5

    def test_zero_clouds(self):
        """无云 → 低品质分。"""
        grid = [0.0] * 9
        result = compute_quality(0.0, 0.0, grid, grid, QUALITY_CONFIG)
        assert result["score"] < 0.2

    def test_result_structure(self):
        grid = [0.5] * 9
        result = compute_quality(0.5, 0.2, grid, grid, QUALITY_CONFIG)
        assert "score" in result
        assert "hcc" in result
        assert "mcc" in result
        assert "boundary" in result
