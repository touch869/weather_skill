"""惩罚分模块测试。"""

import pytest
from model.penalty_score import (
    low_cloud_penalty,
    clarity_penalty,
    humidity_clarity_proxy,
    compute_penalty,
)


PENALTY_CONFIG = {
    "lcc_penalty_threshold": 0.30,
    "aod_penalty_threshold": 0.50,
    "lcc_weight": 0.50,
    "aod_weight": 0.50,
}


class TestLowCloudPenalty:
    def test_no_low_cloud(self):
        assert low_cloud_penalty(0.0) == 1.0

    def test_below_threshold(self):
        assert low_cloud_penalty(0.29) == 1.0

    def test_at_threshold(self):
        assert low_cloud_penalty(0.30) == 1.0

    def test_above_threshold(self):
        s = low_cloud_penalty(0.65)
        assert abs(s - 0.5) < 0.05

    def test_full_cover(self):
        assert low_cloud_penalty(1.0) == 0.0


class TestClarityPenalty:
    def test_clean_air(self):
        assert clarity_penalty(0.0) == 1.0

    def test_moderate_aod(self):
        s = clarity_penalty(0.30)
        assert 0.7 < s < 0.9

    def test_heavy_aod(self):
        assert clarity_penalty(1.5) == 0.0

    def test_threshold(self):
        # AOD = threshold*0.5 → 满分的 2/3 左右
        s = clarity_penalty(0.25)
        assert 0.7 < s < 0.9


class TestHumidityClarityProxy:
    def test_dry_clear(self):
        assert humidity_clarity_proxy(40, 30000) == 1.0

    def test_humid_foggy(self):
        s = humidity_clarity_proxy(95, 1000)
        assert s < 0.1

    def test_moderate(self):
        s = humidity_clarity_proxy(65, 10000)
        assert 0.3 < s < 0.8


class TestComputePenalty:
    def test_with_aod(self):
        result = compute_penalty(0.1, 0.15, PENALTY_CONFIG)
        assert result["aod_used"] is True
        assert result["score"] > 0.7

    def test_without_aod(self):
        result = compute_penalty(0.1, None, PENALTY_CONFIG, humidity=50, visibility=20000)
        assert result["aod_used"] is False
        assert result["score"] > 0.5

    def test_no_data(self):
        result = compute_penalty(0.1, None, PENALTY_CONFIG)
        assert result["aod_used"] is False
        # 乘法合成：lcc_s=1.0, clarity_s=0.5 → 0.5
        assert abs(result["score"] - 0.5) < 0.01

    def test_worst_case(self):
        result = compute_penalty(1.0, 1.5, PENALTY_CONFIG)
        assert result["score"] == 0.0

    def test_best_case(self):
        result = compute_penalty(0.0, 0.0, PENALTY_CONFIG)
        assert result["score"] == 1.0

    def test_multiplicative_lcc_zero_kills_score(self):
        """乘法：低云满云（致命）即使透明度满分也归零。"""
        result = compute_penalty(1.0, 0.0, PENALTY_CONFIG)
        assert result["score"] == 0.0

    def test_multiplicative_clarity_zero_kills_score(self):
        """乘法：AOD 极高（致命）即使无低云也归零。"""
        result = compute_penalty(0.0, 1.5, PENALTY_CONFIG)
        assert result["score"] == 0.0

    def test_multiplicative_not_additive(self):
        """乘法而非加法：lcc=0.5, clarity=1.0 → 0.5 而非加法 0.75。"""
        result = compute_penalty(0.65, 0.0, PENALTY_CONFIG)
        # 加法会给 0.5*0.5 + 1.0*0.5 = 0.75；乘法给 0.5*1.0 = 0.5
        assert abs(result["score"] - 0.5) < 0.01

    def test_weights_ignored_in_multiplicative(self):
        """乘法合成下，weight 字段不再影响结果（任一短板致命，权重失去意义）。"""
        config_a = {"lcc_penalty_threshold": 0.30, "aod_penalty_threshold": 0.50,
                    "lcc_weight": 0.50, "aod_weight": 0.50}
        config_b = {"lcc_penalty_threshold": 0.30, "aod_penalty_threshold": 0.50,
                    "lcc_weight": 0.90, "aod_weight": 0.10}
        r_a = compute_penalty(0.65, 0.15, config_a)
        r_b = compute_penalty(0.65, 0.15, config_b)
        assert abs(r_a["score"] - r_b["score"]) < 0.001

    def test_score_range(self):
        """乘法合成结果仍在 [0, 1] 范围内。"""
        for lcc in [0.0, 0.3, 0.5, 0.8, 1.0]:
            for aod in [0.0, 0.15, 0.5, 1.0, 1.5]:
                s = compute_penalty(lcc, aod, PENALTY_CONFIG)["score"]
                assert 0.0 <= s <= 1.0, f"out of range: lcc={lcc} aod={aod} → {s}"
