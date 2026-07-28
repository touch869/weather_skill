"""补充修正模块测试。"""

import pytest
from model.correction import (
    pressure_trend_bonus,
    wind_penalty,
    rain_penalty,
    compute_correction,
)


CORRECTION_CONFIG = {
    "pressure_rising_bonus_max": 0.10,
    "wind_penalty_threshold": 8.0,
    "wind_penalty_max": 0.05,
    "rain_penalty_threshold": 0.10,
    "rain_penalty_max": 0.20,
}


class TestPressureTrendBonus:
    def test_stable(self):
        assert pressure_trend_bonus(1010, 1010) == 0.0

    def test_rising(self):
        s = pressure_trend_bonus(1015, 1012)
        assert 0 < s <= 0.10

    def test_falling(self):
        s = pressure_trend_bonus(1009, 1012)
        assert -0.10 <= s < 0

    def test_max_rise(self):
        s = pressure_trend_bonus(1020, 1010)
        assert abs(s - 0.10) < 0.01

    def test_max_fall(self):
        s = pressure_trend_bonus(1000, 1010)
        assert abs(s - (-0.10)) < 0.01


class TestWindPenalty:
    def test_calm(self):
        assert wind_penalty(2.0) == 0.0

    def test_moderate(self):
        assert wind_penalty(5.0) == 0.0  # 低于阈值

    def test_strong(self):
        s = wind_penalty(12.0)
        assert -0.05 <= s < 0

    def test_extreme(self):
        s = wind_penalty(20.0)
        assert abs(s - (-0.05)) < 0.01


class TestRainPenalty:
    def test_dry(self):
        assert rain_penalty(0.0) == 0.0

    def test_light(self):
        assert rain_penalty(0.05) == 0.0  # 低于阈值

    def test_moderate(self):
        s = rain_penalty(2.0)
        assert -0.20 <= s < 0

    def test_heavy(self):
        s = rain_penalty(10.0)
        assert abs(s - (-0.20)) < 0.01


class TestComputeCorrection:
    def test_good_weather(self):
        """气压上升 + 微风 + 无雨 → 正修正。"""
        result = compute_correction(1015, 1010, 3.0, 0.0, CORRECTION_CONFIG)
        assert result["total"] > 0

    def test_bad_weather(self):
        """气压下降 + 大风 + 暴雨 → 负修正。"""
        result = compute_correction(1005, 1010, 15.0, 5.0, CORRECTION_CONFIG)
        assert result["total"] < -0.2

    def test_neutral(self):
        result = compute_correction(1010, 1010, 3.0, 0.0, CORRECTION_CONFIG)
        assert abs(result["total"]) < 0.01

    def test_result_structure(self):
        result = compute_correction(1010, 1010, 3.0, 0.0, CORRECTION_CONFIG)
        assert "total" in result
        assert "pressure" in result
        assert "wind" in result
        assert "rain" in result

    def test_none_inputs_treated_as_neutral(self):
        """None 输入应视为中性值（不崩溃）。

        真实数据中 parser 可能对某些变量返回 None（如 precipitation 缺失）。
        compute_correction 应容错：None pressure → 无趋势、None wind → 0、
        None precip → 0。
        """
        result = compute_correction(None, None, None, None, CORRECTION_CONFIG)
        assert "total" in result
        # None 输入应给中性结果
        assert result["pressure"] == 0.0
        assert result["wind"] == 0.0
        assert result["rain"] == 0.0
        assert result["total"] == 0.0

    def test_partial_none_inputs(self):
        """部分 None 输入应只影响对应项。"""
        result = compute_correction(1013, 1010, None, None, CORRECTION_CONFIG)
        # pressure 正常算（上升 → 正修正）
        assert result["pressure"] > 0.0
        # wind/rain None → 0
        assert result["wind"] == 0.0
        assert result["rain"] == 0.0
