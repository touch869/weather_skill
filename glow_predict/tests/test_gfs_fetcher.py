"""GFS fetcher 测试 — 下载校验逻辑。"""

import logging
import pytest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock
import xarray as xr
import numpy as np

from data.gfs_fetcher import (
    validate_gfs_grib,
    download_gfs_grib,
    download_gfs_all_vars,
    find_latest_gfs_run,
)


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


class TestDownloadGfsAllVarsBatchFailure:
    """批次部分失败时不返回残缺结果。

    真实故障：NOMADS 连接中断，batch1（云变量 HDCDC/MCDC/LCDC）下载失败、
    batch2（风场 UGRD/VGRD）成功，download_gfs_all_vars 返回 {"batch2": path}
    非空 → caller 误判数据完整 → parse 出只有风场的 weather → compute_quality
    拿到 hcc=None。比崩溃更危险：静默用残缺数据算出错误分数。
    期望：缺关键批次时返回 {}，让 caller 走 RuntimeError 分支明确报错。
    """

    def test_batch1_fails_returns_empty_even_if_batch2_ok(self, tmp_path):
        """batch1（云变量）失败 → 返回 {}，即使 batch2（风场）成功。"""
        def fake_download(base_url, run_date, run_hour, fh, variables, bounds, out_path, timeout):
            # batch1 含 HDCDC → 失败；batch2 含 UGRD → 成功
            if "HDCDC" in variables:
                return False
            return True

        with patch("data.gfs_fetcher.download_gfs_grib", side_effect=fake_download):
            result = download_gfs_all_vars(
                "http://example.com", "20260727", "18", 21,
                ["HDCDC", "MCDC", "LCDC", "UGRD", "VGRD"],
                {"north": 40, "south": 20, "west": 100, "east": 130},
                tmp_path, timeout=30,
            )
        assert result == {}

    def test_all_batches_succeed_returns_all(self, tmp_path):
        """全部批次成功 → 返回所有批次（回归保护）。"""
        with patch("data.gfs_fetcher.download_gfs_grib", return_value=True):
            result = download_gfs_all_vars(
                "http://example.com", "20260727", "18", 21,
                ["HDCDC", "UGRD"],
                {"north": 40, "south": 20, "west": 100, "east": 130},
                tmp_path, timeout=30,
            )
        assert "batch1" in result
        assert "batch2" in result

    def test_batch2_fails_returns_empty(self, tmp_path):
        """batch2（风场）失败也返回 {}（任何关键批次失败即整体失败）。"""
        def fake_download(base_url, run_date, run_hour, fh, variables, bounds, out_path, timeout):
            if "UGRD" in variables:
                return False
            return True

        with patch("data.gfs_fetcher.download_gfs_grib", side_effect=fake_download):
            result = download_gfs_all_vars(
                "http://example.com", "20260727", "18", 21,
                ["HDCDC", "UGRD", "VGRD"],
                {"north": 40, "south": 20, "west": 100, "east": 130},
                tmp_path, timeout=30,
            )
        assert result == {}


class TestFindLatestGfsRunStaleData:
    """数据周期偏旧时应明确 warning，不能静默用旧数据。

    真实故障：最新周期（今天 18z/12z/06z）HEAD 请求全部失败（NOMADS 抖动），
    find_latest_gfs_run 静默退到前天周期返回，caller 拿到 run_date 正常算
    lead_hours，但数据实际已偏旧 30+ 小时，预报精度打折用户却不知情。
    期望：返回的周期年龄超过 max_age_hours 时 log warning。
    """

    def test_stale_cycle_logs_warning(self, caplog):
        """最新可用周期偏旧（>max_age）→ 返回它但 warning 提示精度下降。

        场景：now=07-28 02:00UTC，今天/昨天周期都不可用，前天 18z 可用。
        前天 18z 年龄 = 32h > max_age(12) → warning。
        """
        fixed_now = datetime(2026, 7, 28, 2, 0, tzinfo=timezone.utc)

        def fake_head(url, params=None, timeout=10, allow_redirects=True):
            dir_param = params.get("dir", "") if params else ""
            resp = MagicMock()
            # 只有前天 20260726 的目录可用
            resp.status_code = 200 if "20260726" in dir_param else 404
            return resp

        with patch("data.gfs_fetcher.requests.head", side_effect=fake_head):
            with caplog.at_level(logging.WARNING, logger="data.gfs_fetcher"):
                result = find_latest_gfs_run(
                    "http://example.com", max_age_hours=12, cycle="latest",
                    now=fixed_now,
                )

        assert result == ("20260726", "18")
        stale_warnings = [
            r for r in caplog.records
            if r.levelno >= logging.WARNING and ("旧" in r.message or "stal" in r.message.lower())
        ]
        assert len(stale_warnings) >= 1, "偏旧周期应 warning"

    def test_fresh_cycle_no_stale_warning(self, caplog):
        """最新周期新鲜（<max_age）→ 不 warning（回归保护）。

        场景：now=07-28 02:00UTC，今天 00z 可用，年龄 2h < 12 → 不 warning。
        """
        fixed_now = datetime(2026, 7, 28, 2, 0, tzinfo=timezone.utc)

        def fake_head(url, params=None, timeout=10, allow_redirects=True):
            dir_param = params.get("dir", "") if params else ""
            resp = MagicMock()
            resp.status_code = 200 if "20260728" in dir_param else 404
            return resp

        with patch("data.gfs_fetcher.requests.head", side_effect=fake_head):
            with caplog.at_level(logging.WARNING, logger="data.gfs_fetcher"):
                result = find_latest_gfs_run(
                    "http://example.com", max_age_hours=12, cycle="latest",
                    now=fixed_now,
                )

        assert result == ("20260728", "00")
        stale_warnings = [
            r for r in caplog.records
            if r.levelno >= logging.WARNING and ("旧" in r.message or "stal" in r.message.lower())
        ]
        assert len(stale_warnings) == 0, "新鲜周期不应 warning"
