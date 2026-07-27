#!/usr/bin/env python3
"""glow_predict — 晚霞/朝霞预测 CLI 入口。

串联全流程：config → 天文计算 → 数据拉取 → 解析 → 评分 → 存档 → 报告。
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

# 确保工程根目录在 sys.path
PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import Config
from data.db import GlowDB
from data.gfs_fetcher import find_latest_gfs_run, download_gfs_all_vars
from data.cams_fetcher import download_cams_aod
from data.parser import parse_gfs_variables, parse_cams_aod
from model.quality_score import compute_quality
from model.penalty_score import compute_penalty
from model.correction import compute_correction
from model.fusion import fuse
from output.reporter import generate_report
from utils.astronomy import sun_event_time, forecast_hours_for_event, sun_azimuth
from utils.geo import generate_grid_points, snap_to_grid

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("glow_predict")


def predict(
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    event_type: str = "sunset",
    date_str: str | None = None,
    cycle: str | None = None,
    config_path: str | None = None,
    save_to_db: bool = True,
    fetch_data: bool = True,
) -> str:
    """
    执行预测流程，返回报告字符串。

    Args:
        city: 城市名（从 config 匹配），或用 lat/lon 直接指定
        lat, lon: 经纬度（与 city 二选一）
        event_type: "sunset" 或 "sunrise"
        date_str: 目标日期 "YYYY-MM-DD"，None=今天
        cycle: 指定 GFS 周期 "00z"/"06z"/"12z"/"18z"，None=latest
        config_path: config.yaml 路径
        save_to_db: 是否存入数据库
        fetch_data: 是否拉取新数据（False 则只用缓存）

    Returns:
        报告字符串
    """
    cfg = Config(config_path)

    # --- 解析位置 ---
    if city:
        result = cfg.get_city(city)
        if result is None:
            raise ValueError(f"城市 '{city}' 不在 config.yaml 中")
        lat, lon, tz_name = result
        tz_offset = 8 if "Shanghai" in tz_name else 0
    else:
        if lat is None or lon is None:
            raise ValueError("必须提供 city 或 lat+lon")
        city = f"{lat:.2f}°N,{lon:.2f}°E"
        tz_offset = 8

    # --- 解析日期 ---
    if date_str:
        target_date = datetime.strptime(date_str, "%Y-%m-%d")
    else:
        target_date = datetime.now(timezone.utc) + timedelta(hours=tz_offset)

    # --- 天文计算 ---
    event_time = sun_event_time(lat, lon, event_type, target_date, tz_offset)
    event_time_str = event_time.strftime("%H:%M")
    event_date_str = f"{event_time.month}月{event_time.day}日"

    logger.info(f"📍 {city} {event_date_str} {'日落' if event_type == 'sunset' else '日出'} {event_time_str} (北京时间)")

    # --- GFS 预报时效 ---
    forecast_hours = forecast_hours_for_event(event_time, cfg.event_window, cfg.event_interval)
    # 取最接近事件时刻的预报时效作为代表
    event_utc_hour = (event_time.hour - tz_offset) % 24
    best_fh = min(forecast_hours, key=lambda h: abs(h - event_utc_hour))

    logger.info(f"⏰ 需要的预报时效: {forecast_hours}, 选用 f{best_fh:03d}")

    # --- GFS 起跑周期 ---
    cycle_str = cycle if cycle else cfg.forecast_cycle
    run_date, run_hour = find_latest_gfs_run(
        cfg.gfs_base_url,
        cfg.forecast_max_age_hours,
        cycle_str,
    )
    if run_date is None:
        raise RuntimeError("无法找到可用的 GFS 运行周期")

    forecast_run_str = f"GFS {run_date} {run_hour}:00UTC 起跑"
    lead_hours = best_fh

    # --- 格点 ---
    grid_lat, grid_lon = snap_to_grid(lat, lon)
    grid_points = generate_grid_points(grid_lat, grid_lon, cfg.grid_radius, cfg.grid_size)
    bounds = cfg.download_bounds(lat, lon)

    # --- 数据库 ---
    db = GlowDB(cfg.db_path) if save_to_db else None

    # --- 拉取数据 ---
    weather = {}

    if fetch_data:
        # GFS
        logger.info(f"🌐 下载 GFS 数据 (f{best_fh:03d})...")
        gfs_result = download_gfs_all_vars(
            cfg.gfs_base_url,
            run_date,
            run_hour,
            best_fh,
            cfg.gfs_variables,
            bounds,
            cfg.cache_dir,
            cfg.gfs_timeout,
        )
        if gfs_result:
            grib_paths = list(gfs_result.values())
            logger.info(f"📊 解析 GFS GRIB2...")
            weather = parse_gfs_variables(grib_paths, grid_lat, grid_lon, grid_points)

        # 前一时间步的气压（用于趋势）
        prev_fh = best_fh - 3
        if prev_fh >= 1 and prev_fh >= cfg.forecast_hour_min:
            logger.info(f"🌐 下载 GFS 前置时效 (f{prev_fh:03d}) 获取气压趋势...")
            prev_result = download_gfs_all_vars(
                cfg.gfs_base_url, run_date, run_hour, prev_fh,
                ["PRES"], bounds, cfg.cache_dir, cfg.gfs_timeout,
            )
            if prev_result:
                prev_paths = list(prev_result.values())
                prev_data = parse_gfs_variables(prev_paths, grid_lat, grid_lon, grid_points)
                weather["surface_pressure_prev"] = prev_data.get("surface_pressure")
        else:
            weather["surface_pressure_prev"] = weather.get("surface_pressure")

        # CAMS
        aod_val = None
        if cfg.cams_enabled:
            target_date_iso = target_date.strftime("%Y-%m-%d")
            cams_path = cfg.cache_dir / f"cams_{target_date_iso.replace('-', '')}.nc"
            if download_cams_aod(target_date_iso, cams_path, forecast_hours=forecast_hours, dataset=cfg.cams_dataset, timeout=cfg.cams_timeout):
                aod_val = parse_cams_aod(cams_path, lat, lon, event_utc_hour)
        weather["aod550"] = aod_val

    if not weather:
        raise RuntimeError("未能获取任何气象数据")

    # --- 评分 ---
    scoring = cfg.scoring

    # 太阳方位角
    azimuth = sun_azimuth(lat, lon, event_time, tz_offset)
    logger.info(f"🧭 太阳方位角: {azimuth:.1f}°")

    # 品质分（含天边云距离搜索）
    quality_result = compute_quality(
        weather.get("hcc", 0),
        weather.get("mcc", 0),
        weather.get("hcc_2d"),
        lat, lon, azimuth,
        scoring,
    )

    # 惩罚分
    penalty_result = compute_penalty(
        weather.get("lcc", 0),
        weather.get("aod550"),
        scoring["penalty"],
        humidity=weather.get("humidity"),
        visibility=weather.get("visibility"),
    )

    # 修正项
    correction_result = compute_correction(
        weather.get("surface_pressure", 1013),
        weather.get("surface_pressure_prev", 1013),
        weather.get("wind_speed", 0),
        weather.get("precipitation", 0),
        scoring["correction"],
    )

    # 融合
    fusion_result = fuse(quality_result, penalty_result, correction_result)

    # 天边云距离（从品质分提取）
    weather["boundary_distance"] = quality_result.get("boundary_distance", 0)
    weather["boundary_azimuth"] = quality_result.get("boundary_azimuth", 0)
    weather["boundary_gradient"] = quality_result.get("boundary", 0)  # 保持兼容

    logger.info(f"🎯 综合分: {fusion_result['final_score']:.2f}")

    # --- 存档 ---
    if db:
        # 气象数据
        weather_record = {
            "city": city,
            "lat": lat,
            "lon": lon,
            "forecast_run": f"{run_date}{run_hour}",
            "forecast_target": f"{run_date}{run_hour}+f{best_fh:03d}",
            "forecast_hour": best_fh,
            "hcc": weather.get("hcc"),
            "mcc": weather.get("mcc"),
            "lcc": weather.get("lcc"),
            "surface_pressure": weather.get("surface_pressure"),
            "wind_u": weather.get("wind_u"),
            "wind_v": weather.get("wind_v"),
            "wind_speed": weather.get("wind_speed"),
            "precipitation": weather.get("precipitation"),
            "humidity": weather.get("humidity"),
            "visibility": weather.get("visibility"),
            "aod550": weather.get("aod550"),
            "hcc_grid": weather.get("hcc_grid"),
            "mcc_grid": weather.get("mcc_grid"),
            "lcc_grid": weather.get("lcc_grid"),
        }
        db.save_weather(weather_record)

        # 预测结果
        pred_record = {
            "city": city,
            "lat": lat,
            "lon": lon,
            "target_date": target_date.strftime("%Y-%m-%d"),
            "event_type": event_type,
            "best_time": f"{event_time_str}",
            "final_score": fusion_result["final_score"],
            "score_hcc": fusion_result["factors"]["score_hcc"],
            "score_mcc": fusion_result["factors"]["score_mcc"],
            "score_boundary": fusion_result["factors"]["score_boundary"],
            "score_lcc": fusion_result["factors"]["score_lcc"],
            "score_clarity": fusion_result["factors"]["score_clarity"],
            "pressure_bonus": fusion_result["factors"]["pressure_bonus"],
            "wind_penalty": fusion_result["factors"]["wind_penalty"],
            "rain_penalty": fusion_result["factors"]["rain_penalty"],
            "factor_details": json.dumps(fusion_result, ensure_ascii=False),
            "data_source": "GFS+CAMS" if weather.get("aod550") is not None else "GFS-only",
            "forecast_run": f"{run_date}{run_hour}",
        }
        db.save_prediction(pred_record)

    # --- 报告 ---
    data_source = forecast_run_str
    if weather.get("aod550") is not None:
        data_source += " + CAMS AOD"
    else:
        data_source += " (CAMS不可用, 降级模式)"

    best_window_start = (event_time - timedelta(hours=1)).strftime("%H:%M")
    best_window_end = (event_time + timedelta(minutes=30)).strftime("%H:%M")
    best_window = f"{best_window_start}-{best_window_end}"

    report = generate_report(
        city_name=city,
        lat=lat,
        lon=lon,
        event_type=event_type,
        event_time_str=event_time_str,
        event_date_str=event_date_str,
        data_source=data_source,
        forecast_hour=best_fh,
        forecast_run=forecast_run_str,
        lead_hours=lead_hours,
        best_window=best_window,
        weather=weather,
        fusion_result=fusion_result,
        config_scoring=scoring,
        aod_used=penalty_result["aod_used"],
    )

    return report


def main():
    parser = argparse.ArgumentParser(description="晚霞/朝霞预测")
    parser.add_argument("--location", "-l", help="城市名（如 杭州）")
    parser.add_argument("--lat", type=float, help="纬度")
    parser.add_argument("--lon", type=float, help="经度")
    parser.add_argument("--type", "-t", default="sunset", choices=["sunset", "sunrise"], help="事件类型")
    parser.add_argument("--date", "-d", help="目标日期 YYYY-MM-DD")
    parser.add_argument("--cycle", choices=["00z", "06z", "12z", "18z", "latest"], help="GFS 预报周期")
    parser.add_argument("--no-db", action="store_true", help="不存入数据库")
    parser.add_argument("--no-fetch", action="store_true", help="只用缓存，不下载新数据")
    parser.add_argument("--config", help="config.yaml 路径")
    args = parser.parse_args()

    try:
        report = predict(
            city=args.location,
            lat=args.lat,
            lon=args.lon,
            event_type=args.type,
            date_str=args.date,
            cycle=args.cycle,
            config_path=args.config,
            save_to_db=not args.no_db,
            fetch_data=not args.no_fetch,
        )
        print(report)
    except Exception as e:
        logger.error(f"❌ 预测失败: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
