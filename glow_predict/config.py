"""配置加载器 — 读取 config.yaml，提供类型安全的配置访问。"""

from pathlib import Path
from typing import Any
import yaml


class Config:
    """全局配置，从 config.yaml 加载。"""

    def __init__(self, config_path: Path | str | None = None):
        if config_path is None:
            config_path = Path(__file__).parent / "config.yaml"
        self._path = Path(config_path)
        self._data: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        with open(self._path, "r", encoding="utf-8") as f:
            self._data = yaml.safe_load(f)

    # --- 城市配置 ---
    @property
    def cities(self) -> dict[str, dict]:
        return self._data.get("cities", {})

    def get_city(self, name: str) -> tuple[float, float, str] | None:
        """返回 (lat, lon, timezone)，找不到返回 None。"""
        city = self.cities.get(name)
        if city is None:
            return None
        return city["lat"], city["lon"], city.get("timezone", "Asia/Shanghai")

    # --- 网格策略 ---
    @property
    def grid_radius(self) -> float:
        return self._data["grid"]["grid_radius"]

    @property
    def grid_size(self) -> int:
        return self._data["grid"]["grid_size"]

    @property
    def download_padding(self) -> float:
        return self._data["grid"]["download_padding"]

    def download_bounds(self, lat: float, lon: float) -> dict[str, float]:
        """计算 GFS 下载区域边界。"""
        p = self.download_padding
        return {
            "north": min(lat + p, 90.0),
            "south": max(lat - p, -90.0),
            "west": max(lon - p, 0.0),
            "east": min(lon + p, 360.0),
        }

    # --- 时间策略 ---
    @property
    def event_window(self) -> int:
        return self._data["time"]["event_window"]

    @property
    def event_interval(self) -> int:
        return self._data["time"]["event_interval"]

    @property
    def forecast_cycle(self) -> str:
        return self._data["time"]["forecast_cycle"]

    @property
    def forecast_max_age_hours(self) -> int:
        return self._data["time"]["forecast_max_age_hours"]

    @property
    def forecast_hour_min(self) -> int:
        return self._data["time"]["forecast_hour_min"]

    @property
    def forecast_hour_max(self) -> int:
        return self._data["time"]["forecast_hour_max"]

    # --- 数据源 ---
    @property
    def gfs_base_url(self) -> str:
        return self._data["data_source"]["gfs"]["base_url"]

    @property
    def gfs_variables(self) -> list[str]:
        return self._data["data_source"]["gfs"]["variables"]

    @property
    def gfs_timeout(self) -> int:
        return self._data["data_source"]["gfs"]["timeout"]

    @property
    def cams_enabled(self) -> bool:
        return self._data["data_source"]["cams"]["enabled"]

    @property
    def cams_dataset(self) -> str:
        return self._data["data_source"]["cams"]["dataset"]

    @property
    def cams_variables(self) -> list[str]:
        return self._data["data_source"]["cams"]["variables"]

    @property
    def cams_timeout(self) -> int:
        return self._data["data_source"]["cams"]["timeout"]

    # --- 评分超参 ---
    @property
    def scoring(self) -> dict:
        """返回完整的 scoring 配置（含 quality + boundary + penalty + correction）。"""
        return self._data["scoring"]

    # --- 数据库 ---
    @property
    def db_path(self) -> Path:
        return Path(__file__).parent / self._data["database"]["path"]

    @property
    def cache_raw_grib(self) -> bool:
        return self._data["database"]["cache_raw_grib"]

    @property
    def cache_dir(self) -> Path:
        return Path(__file__).parent / self._data["database"]["cache_dir"]

    @property
    def cache_days(self) -> int:
        return self._data["database"]["cache_days"]

    # --- 输出 ---
    @property
    def show_factor_details(self) -> bool:
        return self._data["output"]["show_factor_details"]

    @property
    def show_3x3_grid(self) -> bool:
        return self._data["output"]["show_3x3_grid"]

    @property
    def language(self) -> str:
        return self._data["output"]["language"]
