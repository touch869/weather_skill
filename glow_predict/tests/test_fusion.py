"""融合模块测试。"""

import pytest
from model.fusion import fuse


@pytest.fixture
def quality_result():
    return {"score": 0.8, "hcc": 0.9, "mcc": 0.7, "boundary": 0.6}


@pytest.fixture
def penalty_result():
    return {"score": 0.9, "lcc": 0.95, "clarity": 0.85, "aod_used": True}


@pytest.fixture
def correction_result():
    return {"total": 0.05, "pressure": 0.08, "wind": -0.02, "rain": -0.01}


class TestFuse:
    def test_perfect_conditions(self, quality_result, penalty_result, correction_result):
        """品质高 × 惩罚低 × 正修正 → 高分。"""
        result = fuse(quality_result, penalty_result, correction_result)
        assert result["final_score"] > 0.7

    def test_zero_penalty(self, quality_result, correction_result):
        """惩罚分为 0 → 最终分数 0（一票否决）。"""
        penalty = {"score": 0.0, "lcc": 0.0, "clarity": 0.0, "aod_used": True}
        result = fuse(quality_result, penalty, correction_result)
        assert result["final_score"] == 0.0

    def test_zero_quality(self, penalty_result, correction_result):
        """品质分为 0 → 最终分数 0。"""
        quality = {"score": 0.0, "hcc": 0.0, "mcc": 0.0, "boundary": 0.0}
        result = fuse(quality, penalty_result, correction_result)
        assert result["final_score"] == 0.0

    def test_negative_correction_cap(self, quality_result, penalty_result):
        """负修正不能让分数低于 0。"""
        correction = {"total": -0.5, "pressure": -0.1, "wind": -0.2, "rain": -0.2}
        result = fuse(quality_result, penalty_result, correction)
        assert result["final_score"] >= 0.0

    def test_positive_correction_cap(self, quality_result, penalty_result):
        """正修正不能让分数超过 1。"""
        correction = {"total": 0.5, "pressure": 0.2, "wind": 0.1, "rain": 0.2}
        result = fuse(quality_result, penalty_result, correction)
        assert result["final_score"] <= 1.0

    def test_result_structure(self, quality_result, penalty_result, correction_result):
        result = fuse(quality_result, penalty_result, correction_result)
        assert "final_score" in result
        assert "quality_score" in result
        assert "penalty_score" in result
        assert "correction_total" in result
        assert "factors" in result
        factors = result["factors"]
        assert "score_hcc" in factors
        assert "score_mcc" in factors
        assert "score_boundary" in factors
        assert "score_lcc" in factors
        assert "score_clarity" in factors
        assert "aod_used" in factors
        assert "pressure_bonus" in factors
        assert "wind_penalty" in factors
        assert "rain_penalty" in factors

    def test_formula_correctness(self):
        """验证公式: final = quality × penalty × (1 + correction)。"""
        result = fuse(
            {"score": 0.5, "hcc": 0.5, "mcc": 0.5, "boundary": 0.5},
            {"score": 0.8, "lcc": 0.8, "clarity": 0.8, "aod_used": False},
            {"total": 0.1, "pressure": 0.1, "wind": 0.0, "rain": 0.0},
        )
        expected = 0.5 * 0.8 * 1.1  # 0.44
        assert abs(result["final_score"] - expected) < 0.001
