"""惩罚分模块 — 低云惩罚 + 大气透明度惩罚。"""


def low_cloud_penalty(lcc: float, threshold: float = 0.30) -> float:
    """
    低云惩罚分：低云越少越好。
    lcc <= threshold → 1.0（无惩罚）
    lcc > threshold → 线性下降到 0

    >>> low_cloud_penalty(0.0)
    1.0
    >>> low_cloud_penalty(1.0)
    0.0
    >>> round(low_cloud_penalty(0.30), 1)
    1.0
    >>> round(low_cloud_penalty(0.65), 2)
    0.5
    """
    if lcc <= threshold:
        return 1.0
    remaining = 1.0 - threshold
    excess = lcc - threshold
    return max(0.0, 1.0 - excess / remaining)


def clarity_penalty(aod: float, threshold: float = 0.50) -> float:
    """
    大气透明度惩罚：AOD 越低越好。
    aod <= 0 → 1.0（理论上最干净）
    aod >= threshold*3 → 0.0（极浑浊）

    >>> clarity_penalty(0.0)
    1.0
    >>> round(clarity_penalty(0.15), 2)
    0.9
    >>> clarity_penalty(1.5)
    0.0
    """
    max_aod = threshold * 3  # 3 倍阈值处归零
    if aod <= 0:
        return 1.0
    if aod >= max_aod:
        return 0.0
    return 1.0 - (aod / max_aod)


def humidity_clarity_proxy(humidity: float, visibility: float) -> float:
    """
    降级方案：无 AOD 时用湿度+能见度近似大气透明度。

    Args:
        humidity: 相对湿度 % (0-100)
        visibility: 能见度 m

    Returns:
        0-1 透明度分数

    >>> round(humidity_clarity_proxy(40, 30000), 1)
    1.0
    >>> round(humidity_clarity_proxy(95, 1000), 1)
    0.0
    """
    # 湿度分：40% 以下满分，90% 以上 0 分
    if humidity <= 40:
        h_score = 1.0
    elif humidity >= 90:
        h_score = 0.0
    else:
        h_score = 1.0 - (humidity - 40) / 50

    # 能见度分：10km 以上满分，1km 以下 0 分
    vis_km = visibility / 1000
    if vis_km >= 10:
        v_score = 1.0
    elif vis_km <= 1:
        v_score = 0.0
    else:
        v_score = (vis_km - 1) / 9

    return max(0.0, min(1.0, h_score * 0.5 + v_score * 0.5))


def compute_penalty(
    lcc: float,
    aod: float | None,
    config: dict,
    humidity: float | None = None,
    visibility: float | None = None,
) -> dict:
    """
    计算惩罚分。

    Args:
        lcc: 低云覆盖 0-1
        aod: AOD 550nm（None 则用降级方案）
        config: scoring.penalty 配置字典
        humidity, visibility: 降级方案参数

    Returns:
        {"score": float, "lcc": float, "clarity": float, "aod_used": bool}
    """
    p = config
    lcc_s = low_cloud_penalty(lcc, p["lcc_penalty_threshold"])

    if aod is not None:
        clarity_s = clarity_penalty(aod, p["aod_penalty_threshold"])
        aod_used = True
    elif humidity is not None and visibility is not None:
        clarity_s = humidity_clarity_proxy(humidity, visibility)
        aod_used = False
    else:
        clarity_s = 0.5  # 无数据时给中性分
        aod_used = False

    # 乘法合成：任一短板致命，符合 chromasky 物理模型
    # （chromasky glow_index.py: penalty = np.prod([all_scores[f] for f in penalty_factors])）
    score = lcc_s * clarity_s

    return {
        "score": max(0.0, min(1.0, score)),
        "lcc": lcc_s,
        "clarity": clarity_s,
        "aod_used": aod_used,
    }
