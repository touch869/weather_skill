"""报告生成模块 — 从 config 超参回填注释，输出给 agent 读的数据卡片。"""

from typing import Any


def format_score_bar(score: float) -> str:
    """0-1 分转简单标记。"""
    if score >= 0.7:
        return "高"
    elif score >= 0.4:
        return "中"
    else:
        return "低"


def describe_cloud_status(value: float, optimal_min: float, optimal_max: float) -> str:
    if optimal_min <= value <= optimal_max:
        return "当前处于理想区间"
    elif value < optimal_min:
        return f"当前偏低 (理想 {optimal_min}-{optimal_max})"
    else:
        return f"当前偏高 (理想 {optimal_min}-{optimal_max})"


def describe_low_cloud(lcc: float, threshold: float) -> str:
    if lcc < threshold:
        return f"当前优秀 ({lcc:.2f}<{threshold})"
    elif lcc < threshold + 0.2:
        return f"当前尚可 ({lcc:.2f}, 阈值{threshold})"
    else:
        return f"当前较差 ({lcc:.2f}>{threshold})"


def describe_aod(aod: float, threshold: float) -> str:
    if aod < threshold:
        return f"当前较干净 ({aod:.2f}<{threshold})"
    elif aod < threshold * 2:
        return f"当前尚可 ({aod:.2f})"
    else:
        return f"当前浑浊 ({aod:.2f}>{threshold:.2f})"


def describe_wind(speed: float, threshold: float) -> str:
    if speed < threshold:
        return f"当前无影响 ({speed:.1f}m/s<{threshold})"
    elif speed < threshold + 4:
        return f"当前略大 ({speed:.1f}m/s, 阈值{threshold})"
    else:
        return f"当前较大 ({speed:.1f}m/s>{threshold})"


def describe_rain(precip: float, threshold: float) -> str:
    if precip <= threshold:
        return f"当前无影响 ({precip:.2f}mm)"
    else:
        return f"当前有降水 ({precip:.2f}mm>{threshold})"


def describe_pressure_trend(delta: float) -> str:
    if delta > 0:
        return f"上升{delta:.0f}hPa, 利好"
    elif delta < 0:
        return f"下降{abs(delta):.0f}hPa, 不利"
    else:
        return "平稳"


def generate_report(
    city_name: str,
    lat: float,
    lon: float,
    event_type: str,
    event_time_str: str,
    event_date_str: str,
    data_source: str,
    forecast_hour: int,
    forecast_run: str,
    lead_hours: int,
    best_window: str,
    weather: dict[str, Any],
    fusion_result: dict[str, Any],
    config_scoring: dict,
    aod_used: bool,
) -> str:
    """
    生成完整预测报告。

    所有阈值/区间从 config_scoring 读取，不硬编码。

    Args:
        city_name: 城市名
        lat, lon: 经纬度
        event_type: "sunset" / "sunrise"
        event_time_str: 事件本地时间字符串，如 "19:08"
        event_date_str: 日期字符串，如 "7月27日"
        data_source: 数据源描述
        forecast_hour: GFS 预报时效
        forecast_run: GFS 起跑周期描述
        lead_hours: 预报提前量（小时）
        best_window: 最佳观测时段
        weather: 原始气象数据字典
        fusion_result: fusion.fuse() 返回值
        config_scoring: config.yaml 的 scoring 段
        aod_used: 是否使用了 AOD 数据

    Returns:
        报告字符串
    """
    q = config_scoring["quality"]
    p = config_scoring["penalty"]
    c = config_scoring["correction"]

    event_label = "日落" if event_type == "sunset" else "日出"

    lines = []
    lines.append("[晚霞预测报告]" if event_type == "sunset" else "[朝霞预测报告]")
    lines.append(f"地点: {city_name} {lat:.2f}°N {lon:.2f}°E")
    lines.append(f"事件: {event_date_str} {event_label} {event_time_str} (北京时间)")
    lines.append(f"数据源: {data_source}")
    lines.append(f"预报依据: {event_label}时段对应 GFS 第{forecast_hour}小时预报 (起跑后{forecast_hour}小时)")
    lines.append(f"预报提前量: 约提前{lead_hours}小时获知结果")
    lines.append(f"最佳观测时段: {best_window} (北京时间)")
    lines.append("")

    # 原始气象数据
    lines.append("[原始气象数据]")
    hcc = weather.get("hcc", 0)
    mcc = weather.get("mcc", 0)
    lcc = weather.get("lcc", 0)
    pres = weather.get("surface_pressure")
    pres_prev = weather.get("surface_pressure_prev")
    wind = weather.get("wind_speed", 0)
    precip = weather.get("precipitation", 0)
    humidity = weather.get("humidity")
    visibility = weather.get("visibility")
    aod = weather.get("aod550")
    boundary_dist = weather.get("boundary_distance", 0)
    boundary_az = weather.get("boundary_azimuth", 0)
    boundary_max = config_scoring.get("boundary", {}).get("max_search_distance", 200)

    lines.append(
        f"高云覆盖: {hcc:.2f}          "
        f"(理想区间 {q['hcc_optimal_min']:.2f}-{q['hcc_optimal_max']:.2f}, "
        f"{describe_cloud_status(hcc, q['hcc_optimal_min'], q['hcc_optimal_max'])})"
    )
    lines.append(
        f"中云覆盖: {mcc:.2f}          "
        f"(理想区间 {q['mcc_optimal_min']:.2f}-{q['mcc_optimal_max']:.2f}, "
        f"{describe_cloud_status(mcc, q['mcc_optimal_min'], q['mcc_optimal_max'])})"
    )
    lines.append(
        f"低云覆盖: {lcc:.2f}          "
        f"(越低越好, <{p['lcc_penalty_threshold']:.2f} 无遮挡, "
        f"{describe_low_cloud(lcc, p['lcc_penalty_threshold'])})"
    )

    if pres is not None and pres_prev is not None:
        pres_delta = pres - pres_prev
        lines.append(
            f"地面气压: {pres:.0f} hPa       "
            f"({event_label}前3小时 {pres_prev:.0f}→{pres:.0f}, "
            f"{describe_pressure_trend(pres_delta)})"
        )
    elif pres is not None:
        lines.append(f"地面气压: {pres:.0f} hPa")

    lines.append(
        f"风速: {wind:.1f} m/s           "
        f"(阈值<{c['wind_penalty_threshold']:.0f} 无影响, "
        f"{describe_wind(wind, c['wind_penalty_threshold'])})"
    )
    lines.append(
        f"降水: {precip:.2f} mm              "
        f"(阈值>{c['rain_penalty_threshold']:.2f}mm 不利, "
        f"{describe_rain(precip, c['rain_penalty_threshold'])})"
    )

    if humidity is not None:
        lines.append(
            f"湿度: {humidity:.0f}%               "
            f"(仅AOD不可用时参考, <40%好)"
        )
    if visibility is not None:
        vis_km = visibility / 1000
        lines.append(
            f"能见度: {visibility:.0f} m         "
            f"(仅AOD不可用时参考, >10km好, 当前{vis_km:.0f}km)"
        )

    if aod is not None and aod_used:
        lines.append(
            f"AOD550: {aod:.2f}            "
            f"(<{p['aod_penalty_threshold']:.1f}干净 >{(p['aod_penalty_threshold']*2):.1f}浑浊, "
            f"{describe_aod(aod, p['aod_penalty_threshold'])})"
        )
    elif aod_used:
        lines.append("AOD550: 不可用 (降级使用湿度+能见度)")

    if boundary_dist >= boundary_max:
        bnd_desc = f">{boundary_max:.0f}km 四面满云"
    else:
        bnd_desc = f"{boundary_dist:.0f}km (方位{boundary_az:.0f}°) 有云缝"
    lines.append(
        f"天边云距离: {bnd_desc}         "
        f"(越近越好, <30km最佳)"
    )
    lines.append("")

    # 评分
    factors = fusion_result["factors"]
    lines.append("[评分]")
    lines.append(f"品质分: {fusion_result['quality_score']:.2f}")
    lines.append(
        f"  ├─ 高云品质: {factors['score_hcc']:.2f}      "
        f"({hcc:.2f}{'落在理想区间内' if q['hcc_optimal_min'] <= hcc <= q['hcc_optimal_max'] else '偏离理想区间'})"
    )
    lines.append(
        f"  ├─ 中云品质: {factors['score_mcc']:.2f}      "
        f"({mcc:.2f}{'处于理想区间' if q['mcc_optimal_min'] <= mcc <= q['mcc_optimal_max'] else '偏离理想区间'})"
    )
    bnd_score = factors["score_boundary"]
    if bnd_score >= 0.7:
        bnd_desc = "近处有云缝, 光线可穿透"
    elif bnd_score >= 0.4:
        bnd_desc = "有一定距离, 云缝较远"
    else:
        bnd_desc = "四面满云或云缝很远"
    lines.append(f"  └─ 天边云: {bnd_score:.2f}        ({bnd_desc})")

    lines.append(f"惩罚分: {fusion_result['penalty_score']:.2f}")
    lines.append(
        f"  ├─ 低云: {factors['score_lcc']:.2f}          "
        f"({'无遮挡' if lcc < p['lcc_penalty_threshold'] else '有遮挡'})"
    )
    clarity_note = f"AOD {aod:.2f}" if (aod is not None and aod_used) else "降级模式"
    clarity_desc = "大气较干净" if factors["score_clarity"] > 0.7 else \
                   "略有气溶胶" if factors["score_clarity"] > 0.4 else "大气浑浊"
    lines.append(f"  └─ 透明度: {factors['score_clarity']:.2f}        ({clarity_note}, {clarity_desc})")

    lines.append(f"修正项: {fusion_result['correction_total']:+.2f}")
    lines.append(
        f"  ├─ 气压: {factors['pressure_bonus']:+.2f}         "
        f"({'上升趋势, 天气转好' if factors['pressure_bonus'] > 0 else '下降趋势, 天气转差' if factors['pressure_bonus'] < 0 else '平稳'})"
    )
    lines.append(f"  ├─ 风速: {factors['wind_penalty']:.2f}             ({wind:.1f}m/s, {'无影响' if factors['wind_penalty'] == 0 else '有影响'})")
    lines.append(f"  └─ 降水: {factors['rain_penalty']:.2f}             ({precip:.2f}mm, {'无影响' if factors['rain_penalty'] == 0 else '有影响'})")

    lines.append(f"综合分: {fusion_result['final_score']:.2f}")
    lines.append("")

    # 参考分级
    final = fusion_result["final_score"]
    lines.append("[参考分级]")
    lines.append(">0.7 大概率有霞")
    lines.append("0.4-0.7 有一定可能")
    lines.append("<0.4 基本没戏")

    return "\n".join(lines)
