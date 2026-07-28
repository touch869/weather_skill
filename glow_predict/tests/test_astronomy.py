"""天文计算模块测试。"""

from datetime import datetime, timezone, timedelta
import pytest
from utils.astronomy import (
    sun_event_time,
    forecast_hours_for_event,
    get_observer,
    sun_azimuth,
)
import ephem


class TestGetObserver:
    def test_creates_observer(self):
        obs = get_observer(30.27, 120.16)
        # ephem 内部转弧度，检查字符串表示
        assert "30:16" in str(obs.lat)
        assert "120:09" in str(obs.lon)


class TestSunEventTime:
    def test_sunset_returns_datetime(self):
        t = sun_event_time(30.27, 120.16, "sunset")
        assert isinstance(t, datetime)

    def test_sunrise_returns_datetime(self):
        t = sun_event_time(30.27, 120.16, "sunrise")
        assert isinstance(t, datetime)

    def test_invalid_event_raises(self):
        with pytest.raises(ValueError, match="Unknown event"):
            sun_event_time(30.27, 120.16, "noon")

    def test_sunset_summer_hangzhou(self):
        """杭州 7 月日落应该在 19:00 前后。"""
        t = sun_event_time(30.27, 120.16, "sunset")
        # 7 月杭州日落约 19:00-19:10
        assert 18 <= t.hour <= 20

    def test_sunrise_summer_hangzhou(self):
        """杭州 7 月日出应该在 05:00-06:00。"""
        t = sun_event_time(30.27, 120.16, "sunrise")
        assert 4 <= t.hour <= 7

    def test_sunset_north_vs_south(self):
        """夏天北方日落比南方晚。"""
        t_beijing = sun_event_time(39.9, 116.4, "sunset")
        t_guangzhou = sun_event_time(23.1, 113.3, "sunset")
        # 北方日落更晚
        assert t_beijing.hour >= t_guangzhou.hour

    def test_specific_date(self):
        """指定日期计算。"""
        # 2026-07-26 12:00 UTC (20:00 北京时间)
        utc_date = datetime(2026, 7, 26, 12, 0, tzinfo=timezone.utc)
        t = sun_event_time(30.27, 120.16, "sunset", date=utc_date)
        assert isinstance(t, datetime)

    def test_returns_local_timezone_not_utc(self):
        """返回值的 tzinfo 应反映本地时区（+08:00），不是 UTC。

        旧 bug：utc_time + timedelta(hours=8) 后 tzinfo 仍为 UTC，
        导致下游（如 sun_azimuth）把本地时间当 UTC 用，方位角算错。
        """
        t = sun_event_time(30.27, 120.16, "sunset", tz_offset=8)
        assert t.tzinfo is not None
        # 北京时间 UTC+8
        assert t.utcoffset() == timedelta(hours=8)

    def test_custom_tz_offset_reflected(self):
        """tz_offset=0 (UTC) 时返回值的 tzinfo 应为 UTC。"""
        t = sun_event_time(30.27, 120.16, "sunset", tz_offset=0)
        assert t.utcoffset() == timedelta(hours=0)


class TestForecastHoursForEvent:
    def test_window_4(self):
        # 假设日落本地时间 19:00，UTC 11:00
        event_time = datetime(2026, 7, 26, 19, 0)  # 本地时间
        hours = forecast_hours_for_event(event_time, event_window=4, event_interval=1)
        assert len(hours) == 9  # 7,8,9,10,11,12,13,14,15
        assert all(0 <= h <= 23 for h in hours)

    def test_window_2(self):
        event_time = datetime(2026, 7, 26, 19, 0)
        hours = forecast_hours_for_event(event_time, event_window=2, event_interval=1)
        assert len(hours) == 5

    def test_window_2_interval_2(self):
        event_time = datetime(2026, 7, 26, 19, 0)
        hours = forecast_hours_for_event(event_time, event_window=2, event_interval=2)
        assert len(hours) == 5  # 7,9,11,13,15 全部 >=0


class TestSunAzimuth:
    """4b.5: 太阳方位角，用于天边云射线搜索方向（4b.3 输入）。"""

    def test_returns_float_in_range(self):
        """返回 [0, 360) 范围的 float。"""
        az = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0))
        assert isinstance(az, float)
        assert 0.0 <= az < 360.0

    def test_sunset_hours_western_quadrant(self):
        """日落时刻（本地 19:00 北京）方位角应在 270-310°（西偏北）。"""
        az = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0))
        assert 270.0 <= az <= 310.0, f"sunset az should be west, got {az}"

    def test_sunrise_hours_eastern_quadrant(self):
        """日出时刻（本地 05:30 北京）方位角应在 60-120°（东偏南）。"""
        az = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 5, 30))
        assert 60.0 <= az <= 120.0, f"sunrise az should be east, got {az}"

    def test_noon_southern(self):
        """正午时刻（本地 12:00 北京）方位角应在 170-190°（偏南）。

        北半球正午太阳在正南方。
        """
        az = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 12, 0))
        assert 170.0 <= az <= 190.0, f"noon az should be south, got {az}"

    def test_local_time_converted_to_utc(self):
        """传入本地时间应内部转 UTC 计算，结果与显式 UTC 一致。"""
        local_t = datetime(2026, 7, 27, 19, 0)  # 北京时间 19:00
        utc_t = datetime(2026, 7, 27, 11, 0, tzinfo=timezone.utc)  # 同一时刻 UTC
        az_local = sun_azimuth(30.27, 120.16, local_t, tz_offset=8)
        az_utc = sun_azimuth(30.27, 120.16, utc_t, tz_offset=8)
        assert abs(az_local - az_utc) < 1.0  # 1° 容差（数值噪声）

    def test_default_tz_offset_is_8(self):
        """默认 tz_offset=8（北京时间）。"""
        # 不传 tz_offset，等价于 tz_offset=8
        az_default = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0))
        az_explicit = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0), tz_offset=8)
        assert abs(az_default - az_explicit) < 0.001

    def test_different_location_different_azimuth(self):
        """同时刻不同经纬度方位角不同。"""
        t = datetime(2026, 7, 27, 19, 0)
        az_hangzhou = sun_azimuth(30.27, 120.16, t)
        az_urumqi = sun_azimuth(43.83, 87.62, t)  # 乌鲁木齐，比杭州晚约 2.2 小时日落
        assert abs(az_hangzhou - az_urumqi) > 5.0  # 同一本地时刻不同经度太阳位置差异大

    def test_azimuth_changes_with_time(self):
        """方位角随时间变化（同一地点不同时刻不同）。"""
        az_noon = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 12, 0))
        az_evening = sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0))
        assert abs(az_noon - az_evening) > 45.0  # 正午到日落差 > 45°
