"""补充修正模块 — 气压趋势 + 风速修正 + 降水修正。"""

import math


def pressure_trend_bonus(
    pressure_now: float,
    pressure_prev: float,
    max_bonus: float = 0.10,
) -> float:
    """
    气压趋势修正：气压上升 → 正修正（天气转好，有利于霞光）。

    Args:
        pressure_now: 当前气压 hPa
        pressure_prev: 前几小时气压 hPa
        max_bonus: 最大正修正值

    Returns:
        -max_bonus ~ +max_bonus 的修正值

    >>> # 气压上升 3 hPa → 天气转好
    >>> round(pressure_trend_bonus(1015, 1012, 0.10), 2)
    0.1
    >>> # 气压下降 3 hPa → 天气转差
    >>> round(pressure_trend_bonus(1009, 1012, 0.10), 2)
    -0.1
    >>> # 气压不变
    >>> round(pressure_trend_bonus(1010, 1010, 0.10), 2)
    0.0
    """
    delta = pressure_now - pressure_prev
    # 3 hPa 变化达到最大修正
    normalized = max(-1.0, min(1.0, delta / 3.0))
    return normalized * max_bonus


def wind_penalty(
    wind_speed_ms: float,
    threshold: float = 8.0,
    max_penalty: float = 0.05,
) -> float:
    """
    风速修正：风速过大 → 负修正（吹散云层结构）。

    Args:
        wind_speed_ms: 风速 m/s
        threshold: 开始扣分的阈值
        max_penalty: 最大扣分值

    Returns:
        -max_penalty ~ 0 的修正值

    >>> round(wind_penalty(2.0, 8.0, 0.05), 2)
    0.0
    >>> round(wind_penalty(15.0, 8.0, 0.05), 2)
    -0.05
    """
    if wind_speed_ms <= threshold:
        return 0.0
    # 8-16 m/s 线性扣分，16+ 到最大
    excess = wind_speed_ms - threshold
    normalized = min(1.0, excess / 8.0)
    return -normalized * max_penalty


def rain_penalty(
    precipitation_mm: float,
    threshold: float = 0.10,
    max_penalty: float = 0.20,
) -> float:
    """
    降水修正：降水 → 负修正。

    Args:
        precipitation_mm: 降水量 mm
        threshold: 开始扣分的阈值
        max_penalty: 最大扣分值

    Returns:
        -max_penalty ~ 0 的修正值

    >>> round(rain_penalty(0.0, 0.10, 0.20), 2)
    0.0
    >>> round(rain_penalty(5.0, 0.10, 0.20), 2)
    -0.2
    """
    if precipitation_mm <= threshold:
        return 0.0
    # 0.1-5mm 线性扣分
    normalized = min(1.0, (precipitation_mm - threshold) / 4.9)
    return -normalized * max_penalty


def compute_correction(
    pressure_now: float,
    pressure_prev: float,
    wind_speed_ms: float,
    precipitation_mm: float,
    config: dict,
) -> dict:
    """
    计算全部补充修正项。

    Args:
        config: scoring.correction 配置字典

    Returns:
        {"total": float, "pressure": float, "wind": float, "rain": float}
    """
    c = config
    # None 容错：parser 可能对缺失变量返回 None，视为中性值
    pressure_now = 1013.0 if pressure_now is None else pressure_now
    pressure_prev = 1013.0 if pressure_prev is None else pressure_prev
    wind_speed_ms = 0.0 if wind_speed_ms is None else wind_speed_ms
    precipitation_mm = 0.0 if precipitation_mm is None else precipitation_mm

    p_bonus = pressure_trend_bonus(
        pressure_now, pressure_prev, c["pressure_rising_bonus_max"]
    )
    w_pen = wind_penalty(
        wind_speed_ms, c["wind_penalty_threshold"], c["wind_penalty_max"]
    )
    r_pen = rain_penalty(
        precipitation_mm, c["rain_penalty_threshold"], c["rain_penalty_max"]
    )
    total = p_bonus + w_pen + r_pen

    return {
        "total": total,
        "pressure": p_bonus,
        "wind": w_pen,
        "rain": r_pen,
    }
