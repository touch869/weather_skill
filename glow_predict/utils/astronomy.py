"""天文计算模块 — 日落日出时间。"""

import math
from datetime import datetime, timezone, timedelta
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
        # date 是“目标本地日 00:00”的 naive 值，ephem 会按 UTC 解释它，
        # 实际落在本地 08:00（UTC+8）——已过当天日出，导致 next_rising
        # 跳到次日（sunrise 事件整体偏后一天；sunset 不受影响）。
        # 减去 tz_offset 对齐到“本地目标日 00:00”，两类事件都落在当天。
        obs.date = date - timedelta(hours=tz_offset)

    if event == "sunset":
        raw = obs.next_setting(ephem.Sun())
    elif event == "sunrise":
        raw = obs.next_rising(ephem.Sun())
    else:
        raise ValueError(f"Unknown event: {event}, use 'sunset' or 'sunrise'")

    # ephem 返回的日期是 UTC
    utc_time = raw.datetime().replace(tzinfo=timezone.utc)
    local_tz = timezone(timedelta(hours=tz_offset))
    local_time = utc_time.astimezone(local_tz)
    return local_time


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


def sun_azimuth(
    lat: float,
    lon: float,
    event_time: datetime,
    tz_offset: int = 8,
) -> float:
    """
    计算指定位置在指定时刻的太阳方位角（0-360°）。

    用于 4b.3 天边云射线搜索方向：日落时阳光从西方射来，
    高云被照亮的方位角即太阳方位角（朝向太阳的方向）。

    Args:
        lat, lon: 观察者经纬度
        event_time: 本地时间（naive datetime，按 tz_offset 解释），
                    或 aware datetime（直接用，tz_offset 被忽略）
        tz_offset: 时区偏移小时数，默认 8（北京时间）

    Returns:
        太阳方位角 0-360°（0=正北，90=正东，180=正南，270=正西）

    >>> # 杭州夏季日落方位角约 290-300°（西偏北）
    >>> 270 <= sun_azimuth(30.27, 120.16, datetime(2026, 7, 27, 19, 0)) <= 310
    True
    """
    obs = ephem.Observer()
    obs.lat = str(lat)
    obs.lon = str(lon)
    obs.elev = 0.0

    # 本地时间 → UTC
    if event_time.tzinfo is not None:
        # aware datetime：直接转 UTC
        utc_time = event_time.astimezone(timezone.utc)
    else:
        # naive datetime：按 tz_offset 解释为本地时间，减去偏移得 UTC
        utc_time = event_time - timedelta(hours=tz_offset)
        utc_time = utc_time.replace(tzinfo=timezone.utc)

    obs.date = utc_time
    sun = ephem.Sun(obs)
    az_rad = float(sun.az)
    return math.degrees(az_rad) % 360.0
