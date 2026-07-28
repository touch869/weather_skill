"""config.yaml 配置测试 — 确保 boundary 参数与代码消费方一致。"""

import pytest
from pathlib import Path
from config import Config


@pytest.fixture
def cfg():
    return Config(Path(__file__).parent.parent / "config.yaml")


class TestBoundaryConfig:
    """4b.6: scoring.boundary 参数（射线搜索）。

    compute_boundary_distance 从 scoring.boundary 读取以下参数。
    """

    def test_boundary_section_exists(self, cfg):
        assert "boundary" in cfg.scoring

    def test_max_search_distance(self, cfg):
        b = cfg.scoring["boundary"]
        assert "max_search_distance" in b
        assert b["max_search_distance"] == 500.0  # 切向几何上限

    def test_search_step(self, cfg):
        b = cfg.scoring["boundary"]
        assert b["search_step"] == 10.0  # chromasky 一致

    def test_optimal_distance(self, cfg):
        b = cfg.scoring["boundary"]
        assert b["optimal_distance"] == 400.0  # chromasky 一致，物理决定

    def test_cloud_zero_threshold(self, cfg):
        b = cfg.scoring["boundary"]
        assert b["cloud_zero_threshold"] == 0.1

    def test_earth_radius(self, cfg):
        b = cfg.scoring["boundary"]
        assert b["earth_radius"] == 6371.0

    def test_no_legacy_gaussian_sigma(self, cfg):
        """旧 3×3 梯度参数应已删除。"""
        b = cfg.scoring["boundary"]
        assert "gaussian_sigma" not in b

    def test_no_legacy_gradient_threshold(self, cfg):
        b = cfg.scoring["boundary"]
        assert "gradient_threshold" not in b


class TestQualityCloudZeroThreshold:
    """4b.2 提前退出阈值（cloud_zero_threshold 在 quality 子树下）。

    compute_quality 从 scoring.quality.cloud_zero_threshold 读，
    与 boundary.cloud_zero_threshold 是两个独立参数
    （一个管头顶无云提前退出，一个管射线晴空判定）。
    """

    def test_cloud_zero_threshold_in_quality(self, cfg):
        q = cfg.scoring["quality"]
        assert "cloud_zero_threshold" in q
        assert q["cloud_zero_threshold"] == 0.1
