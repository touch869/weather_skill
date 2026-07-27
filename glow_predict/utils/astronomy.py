"""天文计算模块 — 日落日出时间。"""

from datetime import datetime, timezone, timedelta
import math
import ephem


def get_observer(lat: float, lon: float, elev: float = 0.0) -> ephem.Observer:
    """创建 ephem 观察者。"""
    obs = ephem.Observer()
    obs.lat = str(lat)
    obs.lon = str(lon)
    obs.elev = elev
    obs.date = datetime.now(timezone.utc)
    return obs


def sun_event_time(
    lat: float,
    lon: float,
    event: str = "sunset",
    date: datetime | None = None,
    tz_offset: int = 8,
) -> datetime:
    """
    计算指定位置的日落/日出时间。

    Args:
        lat, lon: 经纬度
        event: "sunset" 或 "sunrise"
        date: 目标日期（UTC），None=今天
        tz_offset: 时区偏移（小时），默认 +8（北京时间）

    Returns:
        本地时间的 datetime

    >>> # 杭州夏天的日落应该在 18:50-19:10 之间
    >>> t = sun_event_time(30.27, 120.16, "sunset")
    >>> isinstance(t, datetime)
    True
    """
    obs = get_observer(lat, lon)
    if date is not None:
        obs.date = date

    if event == "sunset":
        raw = obs.next_setting(ephem.Sun())
    elif event == "sunrise":
        raw = obs.next_rising(ephem.Sun())
    else:
        raise ValueError(f"Unknown event: {event}, use 'sunset' or 'sunrise'")

    # ephem 返回的日期是 UTC
    utc_time = raw.datetime().replace(tzinfo=timezone.utc)
    local_time = utc_time + timedelta(hours=tz_offset)
    return local_time


def sun_azimuth(
    lat: float,
    lon: float,
    event_time: datetime,
    tz_offset: int = 8,
) -> float:
    """
    计算指定位置在给定时间的太阳方位角（度）。

    0°=北, 90°=东, 180°=南, 270°=西。
    日落时约 280-300°（西偏北），日出时约 60-120°（东偏南）。

    >>> # 杭州夏季日落方位角约 290-300°
    >>> t = sun_event_time(30.27, 120.16, "sunset")
    >>> az = sun_azimuth(30.27, 120.16, t)
    >>> 280 < az < 310
    True
    """
    obs = get_observer(lat, lon)
    # event_time 是本地时间，转 UTC 给 ephem
    utc_time = event_time - timedelta(hours=tz_offset)
    obs.date = utc_time.replace(tzinfo=None)

    sun = ephem.Sun(obs)
    return math.degrees(float(sun.az))


def forecast_hours_for_event(
    event_time: datetime,
    event_window: int = 4,
    event_interval: int = 1,
) -> list[int]:
    """
    根据日落/日出时间，计算需要拉取的 GFS 预报时效（小时）。
    返回相对于当天 00z 的预报小时数列表。

    Example:
        如果日落是 19:00 本地时间（11:00 UTC），
        event_window=4, event_interval=1
        → 返回 [8, 9, 10, 11, 12, 13, 14, 15] (11±4)
    """
    # 转换为 UTC 小时
    utc_hour = event_time.hour  # 已经是 UTC+tz_offset，需要转回
    # 实际上 event_time 是本地时间，我们需要 UTC
    # 这里假设调用方传入的 event_time 已经包含了时区信息
    # 我们从本地小时倒推 UTC 小时
    tz_offset = 8  # 默认北京时间
    utc_hour = (event_time.hour - tz_offset) % 24

    hours = []
    for i in range(-event_window, event_window + 1):
        h = utc_hour + i * event_interval
        if h >= 0:
            hours.append(h)
    return sorted(hours)
