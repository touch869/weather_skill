"""GRIB2 解析模块测试 — 使用缓存的 GRIB2 文件测试 parser。"""

import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
import numpy as np
import xarray as xr

from data.parser import (
    open_grib,
    extract_point_value,
    extract_grid_values,
    parse_gfs_variables,
    parse_cams_aod,
)


# --- Fixtures ---

CACHE_DIR = Path(__file__).parent.parent / "storage" / "cache"


@pytest.fixture
def gfs_cache_exists():
    """检查 GFS 缓存是否存在，不存在则 skip。"""
    gfs_files = list(CACHE_DIR.glob("gfs_*_batch1.grib2"))
    if not gfs_files:
        pytest.skip("无 GFS 缓存文件，跳过 parser 集成测试")
    return gfs_files


@pytest.fixture
def cams_cache_exists():
    """检查 CAMS 缓存是否存在。"""
    cams_files = list(CACHE_DIR.glob("cams_*.nc"))
    if not cams_files:
        pytest.skip("无 CAMS 缓存文件，跳过 parser 集成测试")
    return cams_files


@pytest.fixture
def mock_gfs_dataset():
    """构造一个模拟的 GFS Dataset。"""
    lats = np.array([30.5, 30.25, 30.0, 29.75, 29.5])
    lons = np.array([119.5, 119.75, 120.0, 120.25, 120.5])
    data_hcc = np.random.rand(5, 5) * 100  # 0-100
    data_sp = np.random.rand(5, 5) * 500 + 100000  # ~100000-100500 Pa

    ds = xr.Dataset(
        {
            "hcc": (["latitude", "longitude"], data_hcc, {"units": "%"}),
            "sp": (["latitude", "longitude"], data_sp, {"units": "Pa"}),
        },
        coords={"latitude": lats, "longitude": lons},
    )
    return ds


@pytest.fixture
def mock_cams_dataset():
    """构造一个模拟的 CAMS Dataset。"""
    lats = np.array([30.0, 29.6, 29.2])
    lons = np.array([120.0, 120.4, 120.8])
    periods = np.array([6, 12, 18], dtype="timedelta64[ns]").astype("timedelta64[s]") * 3600
    # forecast_period as timedelta64
    periods_td = np.array(
        [np.timedelta64(6, "h"), np.timedelta64(12, "h"), np.timedelta64(18, "h")]
    )
    data = np.random.rand(3, 1, 3, 3) * 0.5  # AOD 0-0.5

    ds = xr.Dataset(
        {"aod550": (["forecast_period", "forecast_reference_time", "latitude", "longitude"], data)},
        coords={
            "forecast_period": periods_td,
            "forecast_reference_time": np.array(["2026-07-26T12:00:00"], dtype="datetime64[ns]"),
            "latitude": lats,
            "longitude": lons,
        },
    )
    return ds


# --- extract_point_value 单元测试 ---

class TestExtractPointValue:
    def test_basic_extraction(self, mock_gfs_dataset):
        ds = mock_gfs_dataset
        val = extract_point_value(ds, 30.0, 120.0, "hcc")
        assert val is not None
        assert 0 <= val <= 100

    def test_nearest_grid(self, mock_gfs_dataset):
        ds = mock_gfs_dataset
        # 30.1 应该匹配 30.0（最近的格点）
        val = extract_point_value(ds, 30.1, 120.1, "hcc")
        expected = float(ds["hcc"].sel(latitude=30.0, longitude=120.0, method="nearest").values)
        assert val == pytest.approx(expected)

    def test_missing_var(self, mock_gfs_dataset):
        ds = mock_gfs_dataset
        val = extract_point_value(ds, 30.0, 120.0, "nonexistent")
        assert val is None

    def test_fuzzy_match(self, mock_gfs_dataset):
        """测试模糊匹配。"""
        ds = mock_gfs_dataset
        val = extract_point_value(ds, 30.0, 120.0, "HC")
        assert val is not None  # 应该匹配 hcc


# --- extract_grid_values 单元测试 ---

class TestExtractGridValues:
    def test_multiple_points(self, mock_gfs_dataset):
        ds = mock_gfs_dataset
        points = [(30.0, 120.0), (30.25, 120.0), (30.0, 120.25)]
        vals = extract_grid_values(ds, points, "hcc")
        assert len(vals) == 3
        for v in vals:
            assert isinstance(v, float)

    def test_empty_points(self, mock_gfs_dataset):
        ds = mock_gfs_dataset
        vals = extract_grid_values(ds, [], "hcc")
        assert vals == []


# --- parse_gfs_variables 单元测试 ---

class TestParseGfsVariables:
    def test_returns_dict(self, mock_gfs_dataset):
        """用 mock dataset 测试变量解析逻辑。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            grid_points = [
                (30.25, 119.75), (30.25, 120.0), (30.25, 120.25),
                (30.0, 119.75), (30.0, 120.0), (30.0, 120.25),
                (29.75, 119.75), (29.75, 120.0), (29.75, 120.25),
            ]
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=grid_points,
            )
            assert "hcc" in result
            assert "surface_pressure" in result
            assert "hcc_grid" in result
            assert len(result["hcc_grid"]) == 9
            # hcc 应该是 0-1 范围
            assert 0 <= result["hcc"] <= 1
            # 气压应该是 hPa 范围 (~1000)
            assert 900 <= result["surface_pressure"] <= 1100

    def test_missing_file(self):
        result = parse_gfs_variables(
            Path("/nonexistent/path.grib2"),
            center_lat=30.0,
            center_lon=120.0,
            grid_points=[(30.0, 120.0)],
        )
        assert result == {}


class TestHcc2dExtraction:
    """4b.4: parser 返回 hcc_2d 二维网格，供 4b.3 天边云射线搜索用。"""

    def test_returns_hcc_2d_key(self, mock_gfs_dataset):
        """parse_gfs_variables 返回字典里应含 hcc_2d。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            assert "hcc_2d" in result

    def test_hcc_2d_is_dataarray(self, mock_gfs_dataset):
        """hcc_2d 是 xr.DataArray，不是 ndarray 或 list。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            assert isinstance(result["hcc_2d"], xr.DataArray)

    def test_hcc_2d_has_lat_lon_dims(self, mock_gfs_dataset):
        """hcc_2d 应有 latitude 和 longitude 维度。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            da = result["hcc_2d"]
            assert "latitude" in da.dims or "lat" in da.dims
            assert "longitude" in da.dims or "lon" in da.dims

    def test_hcc_2d_values_in_0_1_range(self, mock_gfs_dataset):
        """hcc_2d 的值应该 0-1（GFS 原始 0-100 已 / 100 转换）。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            vals = result["hcc_2d"].values
            assert vals.min() >= 0.0
            assert vals.max() <= 1.0

    def test_hcc_2d_grid_size_matches_download(self, mock_gfs_dataset):
        """hcc_2d 的网格大小应等于下载的 GFS 区域格点数（mock 5×5）。"""
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            da = result["hcc_2d"]
            assert da.sizes.get("latitude", da.sizes.get("lat")) == 5
            assert da.sizes.get("longitude", da.sizes.get("lon")) == 5

    def test_hcc_2d_consistent_with_hcc_grid(self, mock_gfs_dataset):
        """hcc_2d 中心区域与 hcc_grid（3×3）值一致（都是 0-1）。

        hcc_2d 是整个下载区域，hcc_grid 是其中 3×3 格点子集。
        两者应该用同样的单位转换逻辑。
        """
        with patch("data.parser.open_grib", return_value=mock_gfs_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            grid_points = [
                (30.25, 119.75), (30.25, 120.0), (30.25, 120.25),
                (30.0, 119.75), (30.0, 120.0), (30.0, 120.25),
                (29.75, 119.75), (29.75, 120.0), (29.75, 120.25),
            ]
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=grid_points,
            )
            # hcc_grid 是 list[float]，hcc_2d 是 DataArray
            assert all(0.0 <= v <= 1.0 for v in result["hcc_grid"])
            assert (result["hcc_2d"].values >= 0.0).all()
            assert (result["hcc_2d"].values <= 1.0).all()

    def test_hcc_2d_none_when_hcc_missing(self):
        """GFS 文件没有 hcc 变量时，hcc_2d 应为 None（不阻塞其他变量）。"""
        lats = np.array([30.0, 29.75])
        lons = np.array([120.0, 120.25])
        ds = xr.Dataset(
            {"sp": (["latitude", "longitude"], np.random.rand(2, 2) * 100 + 100000)},
            coords={"latitude": lats, "longitude": lons},
        )
        with patch("data.parser.open_grib", return_value=ds), \
             patch("pathlib.Path.exists", return_value=True):
            result = parse_gfs_variables(
                Path("/fake/path.grib2"),
                center_lat=30.0,
                center_lon=120.0,
                grid_points=[(30.0, 120.0)],
            )
            assert result.get("hcc_2d") is None
            # 其他变量仍正常
            assert "surface_pressure" in result


# --- parse_cams_aod 单元测试 ---

class TestParseCamsAod:
    def test_basic_extraction(self, mock_cams_dataset):
        with patch("data.parser.xr.open_dataset", return_value=mock_cams_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            val = parse_cams_aod(Path("/fake/cams.nc"), 30.0, 120.0, target_hour_utc=12)
            assert val is not None
            assert 0 <= val <= 1

    def test_time_selection(self, mock_cams_dataset):
        """不同 target_hour 应该选到不同的 forecast_period。"""
        with patch("data.parser.xr.open_dataset", return_value=mock_cams_dataset), \
             patch("pathlib.Path.exists", return_value=True):
            val_6 = parse_cams_aod(Path("/fake/cams.nc"), 30.0, 120.0, target_hour_utc=6)
            val_18 = parse_cams_aod(Path("/fake/cams.nc"), 30.0, 120.0, target_hour_utc=18)
            assert val_6 is not None
            assert val_18 is not None

    def test_missing_file(self):
        val = parse_cams_aod(Path("/nonexistent.nc"), 30.0, 120.0, 12)
        assert val is None


# --- 集成测试（使用缓存文件） ---

class TestIntegration:
    def test_gfs_cache_parse(self, gfs_cache_exists):
        """用真实缓存文件测试 GFS 解析。"""
        grid_points = [
            (30.25, 119.75), (30.25, 120.0), (30.25, 120.25),
            (30.0, 119.75), (30.0, 120.0), (30.0, 120.25),
            (29.75, 119.75), (29.75, 120.0), (29.75, 120.25),
        ]
        result = parse_gfs_variables(
            gfs_cache_exists,  # 传入文件列表
            center_lat=30.0,
            center_lon=120.0,
            grid_points=grid_points,
        )
        assert len(result) > 0
        assert "hcc" in result
        assert 0 <= result["hcc"] <= 1
        if result.get("surface_pressure") is not None:
            assert 900 <= result["surface_pressure"] <= 1100

    def test_cams_cache_parse(self, cams_cache_exists):
        """用真实缓存文件测试 CAMS 解析。"""
        cams_path = cams_cache_exists[0]
        val = parse_cams_aod(cams_path, 30.27, 120.16, target_hour_utc=11)
        assert val is not None
        assert 0 <= val <= 2  # AOD 正常范围 0-2
