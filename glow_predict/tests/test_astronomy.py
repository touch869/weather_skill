"""天文计算模块测试。"""

from datetime import datetime, timezone, timedelta
import pytest
from utils.astronomy import sun_event_time, forecast_hours_for_event, get_observer, sun_azimuth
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


class TestSunAzimuth:
    def test_sunset_azimuth_west(self):
        """日落方位角应偏西 (270°±30°)。"""
        t = sun_event_time(30.27, 120.16, "sunset")
        az = sun_azimuth(30.27, 120.16, t)
        assert 250 < az < 310

    def test_sunrise_azimuth_east(self):
        """日出方位角应偏东 (60°-120°)。"""
        t = sun_event_time(30.27, 120.16, "sunrise")
        az = sun_azimuth(30.27, 120.16, t)
        assert 60 < az < 120

    def test_azimuth_in_range(self):
        """方位角一定在 0-360。"""
        t = sun_event_time(30.27, 120.16, "sunset")
        az = sun_azimuth(30.27, 120.16, t)
        assert 0 <= az <= 360

    def test_returns_float(self):
        t = sun_event_time(30.27, 120.16, "sunset")
        az = sun_azimuth(30.27, 120.16, t)
        assert isinstance(az, float)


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
