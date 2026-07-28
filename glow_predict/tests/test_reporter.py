"""reporter 测试 — 报告格式化输出。

reporter 是给 agent 读的数据卡片，所有阈值从 config 运行时读取。
重点验证 4b.7 的天边云距离输出格式。
"""

import pytest
from output.reporter import (
    format_score_bar,
    describe_cloud_status,
    describe_low_cloud,
    describe_aod,
    describe_boundary_distance,
    generate_report,
)


SCORING = {
    "quality": {
        "hcc_optimal_min": 0.3, "hcc_optimal_max": 0.7,
        "mcc_optimal_min": 0.1, "mcc_optimal_max": 0.4,
    },
    "penalty": {"lcc_penalty_threshold": 0.3, "aod_penalty_threshold": 0.5},
    "correction": {"wind_penalty_threshold": 8.0, "rain_penalty_threshold": 0.1},
    "boundary": {"optimal_distance": 400.0, "max_search_distance": 500.0,
                 "search_step": 10.0, "cloud_zero_threshold": 0.1, "earth_radius": 6371.0},
}


def _make_fusion(final=0.63, quality=0.68, penalty=0.87, correction=0.07,
                 bnd_score=0.95):
    return {
        "final_score": final, "quality_score": quality,
        "penalty_score": penalty, "correction_total": correction,
        "factors": {
            "score_hcc": 0.8, "score_mcc": 0.55, "score_boundary": bnd_score,
            "score_lcc": 1.0, "score_clarity": 0.74, "aod_used": True,
            "pressure_bonus": 0.07, "wind_penalty": 0.0, "rain_penalty": 0.0,
        },
    }


def _make_weather(boundary_distance=380.0, sun_azimuth=293.0, **overrides):
    w = {
        "hcc": 0.5, "mcc": 0.25, "lcc": 0.1,
        "surface_pressure": 1013, "surface_pressure_prev": 1011,
        "wind_speed": 3.2, "precipitation": 0.0,
        "humidity": 65, "visibility": 12000, "aod550": 0.15,
        "boundary_distance": boundary_distance, "sun_azimuth": sun_azimuth,
    }
    w.update(overrides)
    return w


class TestFormatScoreBar:
    def test_high(self):
        assert format_score_bar(0.8) == "高"

    def test_mid(self):
        assert format_score_bar(0.5) == "中"

    def test_low(self):
        assert format_score_bar(0.2) == "低"


class TestDescribeBoundaryDistance:
    """4b.7: 天边云距离描述（核心新增）。"""

    def test_at_max_means_full_cloud(self):
        """距离 = max → 四面满云无云缝。"""
        assert describe_boundary_distance(500, 400, 500) == "四面满云无云缝"

    def test_near_optimal_good(self):
        """距离接近 optimal → 天边云位置较佳。"""
        assert describe_boundary_distance(380, 400, 500) == "天边云位置较佳"

    def test_at_optimal_threshold(self):
        """距离 = optimal*0.8 → 位置较佳（边界值）。"""
        assert describe_boundary_distance(320, 400, 500) == "天边云位置较佳"

    def test_mid_range_near(self):
        """距离在 optimal*0.4-0.8 之间 → 天边云偏近。"""
        assert describe_boundary_distance(200, 400, 500) == "天边云偏近"

    def test_very_close(self):
        """距离 < optimal*0.4 → 天边云过近。"""
        assert describe_boundary_distance(100, 400, 500) == "天边云过近"

    def test_zero_distance(self):
        """距离=0 → 天边云过近。"""
        assert describe_boundary_distance(0, 400, 500) == "天边云过近"


class TestGenerateReport:
    """完整报告生成 — 验证关键字段从 config 读取、不硬编码。"""

    def test_returns_string(self):
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        assert isinstance(report, str)
        assert len(report) > 0

    def test_contains_boundary_distance(self):
        """报告含'天边云距离'字段（4b.7 新格式）。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(boundary_distance=380, sun_azimuth=293),
            _make_fusion(), SCORING, True,
        )
        assert "天边云距离: 380km" in report
        assert "方位293°" in report

    def test_no_legacy_boundary_gradient(self):
        """不应再有旧的'云边界梯度'字段。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        assert "云边界梯度" not in report

    def test_boundary_threshold_from_config(self):
        """天边云距离的最佳值/max 从 config 读取。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        # config 里 optimal=400, max=500
        assert "最佳~400km" in report
        assert ">500km 无云缝" in report

    def test_boundary_score_section(self):
        """评分段含'天边云'分项。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(bnd_score=0.95), SCORING, True,
        )
        assert "天边云: 0.95" in report

    def test_sunrise_label(self):
        """日出事件报告标题正确。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunrise", "05:30", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "04:30-06:00",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        assert "[朝霞预测报告]" in report
        assert "日出" in report

    def test_sunset_label(self):
        """日落事件报告标题正确。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        assert "[晚霞预测报告]" in report

    def test_final_score_displayed(self):
        """报告显示综合分。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(final=0.63), SCORING, True,
        )
        assert "综合分: 0.63" in report

    def test_reference_grading(self):
        """报告含参考分级。"""
        report = generate_report(
            "杭州", 30.27, 120.16, "sunset", "19:08", "7月27日",
            "GFS+CAMS", 11, "7月27日 00:00UTC", 11, "18:00-19:30",
            _make_weather(), _make_fusion(), SCORING, True,
        )
        assert "大概率有霞" in report
        assert "基本没戏" in report
