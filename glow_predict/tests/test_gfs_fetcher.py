"""GFS fetcher 测试 — 下载校验逻辑。"""

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
import xarray as xr
import numpy as np

from data.gfs_fetcher import validate_gfs_grib, download_gfs_grib


class TestValidateGfsGrib:
    """下载后校验 GRIB 文件是否含预期变量。

    防止残缺下载（如只有 sp 没有 hcc）被当成有效缓存。
    """

    def test_valid_file_with_all_vars(self, tmp_path):
        """含全部预期变量 → True。"""
        ds = xr.Dataset(
            {"hcc": (["latitude", "longitude"], np.zeros((5, 5))),
             "mcc": (["latitude", "longitude"], np.zeros((5, 5))),
             "lcc": (["latitude", "longitude"], np.zeros((5, 5))),
             "sp": (["latitude", "longitude"], np.zeros((5, 5)))},
            coords={"latitude": np.arange(25, 30), "longitude": np.arange(115, 120)},
        )
        path = tmp_path / "test.grib2"
        path.write_bytes(b"dummy")  # 文件需存在
        with patch("data.gfs_fetcher.xr.open_dataset", return_value=ds):
            assert validate_gfs_grib(path, ["HDCDC", "MCDC", "LCDC"]) is True

    def test_missing_required_var(self, tmp_path):
        """缺关键变量（只有 sp 没有 hcc）→ False。"""
        ds = xr.Dataset(
            {"sp": (["latitude", "longitude"], np.zeros((5, 5)))},
            coords={"latitude": np.arange(25, 30), "longitude": np.arange(115, 120)},
        )
        path = tmp_path / "test.grib2"
        path.write_bytes(b"dummy")
        with patch("data.gfs_fetcher.xr.open_dataset", return_value=ds):
            assert validate_gfs_grib(path, ["HDCDC", "MCDC", "LCDC"]) is False

    def test_no_expected_vars_required(self, tmp_path):
        """expected_vars 为空 → 只要文件存在就 True。"""
        ds = xr.Dataset(
            {"sp": (["latitude", "longitude"], np.zeros((5, 5)))},
            coords={"latitude": np.arange(25, 30), "longitude": np.arange(115, 120)},
        )
        path = tmp_path / "test.grib2"
        path.write_bytes(b"dummy")
        # expected_vars=[] 且变量名都不在映射表 → 走"无预期"分支
        with patch("data.gfs_fetcher.xr.open_dataset", return_value=ds):
            assert validate_gfs_grib(path, []) is True

    def test_corrupt_file_returns_false(self, tmp_path):
        """文件损坏（cfgrib 打不开）→ False。"""
        path = tmp_path / "corrupt.grib2"
        path.write_bytes(b"not a grib file")
        with patch("data.gfs_fetcher.xr.open_dataset", side_effect=Exception("parse error")):
            assert validate_gfs_grib(path, ["HDCDC"]) is False

    def test_nonexistent_file_returns_false(self, tmp_path):
        """文件不存在 → False。"""
        path = tmp_path / "nope.grib2"
        assert validate_gfs_grib(path, ["HDCDC"]) is False


class TestDownloadGfsGribValidation:
    """download_gfs_grib 下载后应校验，残缺文件不缓存。"""

    def test_incomplete_download_deleted_and_returns_false(self, tmp_path):
        """下载的文件缺关键变量 → 删除文件，返回 False。"""
        # mock 一个残缺响应（只有 sp）
        incomplete_ds = xr.Dataset(
            {"sp": (["latitude", "longitude"], np.zeros((5, 5)))},
            coords={"latitude": np.arange(25, 30), "longitude": np.arange(115, 120)},
        )
        fake_response = MagicMock()
        fake_response.status_code = 200
        fake_response.iter_content = lambda chunk_size: [b"GRIB" + b"\x00" * 100]
        fake_response.raise_for_status = lambda: None

        out_path = tmp_path / "batch1.grib2"
        with patch("data.gfs_fetcher.requests.get", return_value=fake_response), \
             patch("data.gfs_fetcher.xr.open_dataset", return_value=incomplete_ds), \
             patch("data.gfs_fetcher.validate_gfs_grib", return_value=False) as mock_val:
            result = download_gfs_grib(
                "http://example.com", "20260727", "18", 3,
                ["HDCDC", "MCDC", "LCDC"],
                {"north": 40, "south": 20, "west": 100, "east": 130},
                out_path, timeout=30,
            )
            assert result is False
            # 残缺文件应被删除
            assert not out_path.exists()
            mock_val.assert_called_once()
