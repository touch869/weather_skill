"""数据库模块测试。"""

import tempfile
from pathlib import Path
import pytest
from data.db import GlowDB


@pytest.fixture
def db():
    with tempfile.TemporaryDirectory() as tmp:
        db = GlowDB(Path(tmp) / "test.db")
        yield db


class TestSchema:
    def test_creates_tables(self, db):
        with db._conn() as conn:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()]
        assert "weather_records" in tables
        assert "predictions" in tables
        assert "observations" in tables

    def test_creates_indexes(self, db):
        with db._conn() as conn:
            indexes = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()]
        assert "idx_weather_city_time" in indexes
        assert "idx_predictions_city_date" in indexes


class TestWeatherRecords:
    def test_save_and_read(self, db):
        rid = db.save_weather({
            "city": "杭州", "lat": 30.27, "lon": 120.16,
            "forecast_run": "2026072600",
            "forecast_target": "2026-07-26T11:00:00",
            "forecast_hour": 5,
            "hcc": 0.7, "mcc": 0.2, "lcc": 0.0,
        })
        assert rid > 0

        history = db.get_weather_history("杭州", days=1)
        assert len(history) >= 1
        assert history[0]["hcc"] == 0.7

    def test_grid_json_serialization(self, db):
        db.save_weather({
            "city": "杭州", "lat": 30.27, "lon": 120.16,
            "forecast_run": "2026072600",
            "forecast_target": "2026-07-26T11:00:00",
            "hcc_grid": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
        })
        history = db.get_weather_history("杭州", days=1)
        import json
        grid = json.loads(history[0]["hcc_grid"])
        assert grid == [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


class TestPredictions:
    def test_save_and_read(self, db):
        db.save_prediction({
            "city": "杭州", "lat": 30.27, "lon": 120.16,
            "target_date": "2026-07-26",
            "event_type": "sunset",
            "best_time": "19:00",
            "final_score": 0.42,
            "score_hcc": 0.7,
        })
        preds = db.get_predictions("杭州", days=1)
        assert len(preds) == 1
        assert preds[0]["final_score"] == 0.42


class TestObservations:
    def test_save_and_read(self, db):
        db.save_observation({
            "city": "杭州",
            "event_type": "sunset",
            "actual_score": 0.85,
            "actual_grade": "极佳",
            "notes": "火烧云很美",
        })
        obs = db.get_observations("杭州")
        assert len(obs) == 1
        assert obs[0]["actual_grade"] == "极佳"


class TestAccuracy:
    def test_empty_accuracy(self, db):
        result = db.get_accuracy("杭州")
        assert result["count"] == 0

    def test_with_data(self, db):
        # 预测 0.4，观测 obs_glow=2（归一化 2/3≈0.667），误差 |0.4-0.667|≈0.267
        # get_accuracy 用 obs_glow/3.0 归一化与 final_score 比较（5b.1 设计）
        db.save_prediction({
            "city": "杭州", "lat": 30.27, "lon": 120.16,
            "target_date": "2026-07-26", "event_type": "sunset",
            "final_score": 0.4,
        })
        db.save_observation({
            "city": "杭州", "event_type": "sunset",
            "obs_glow": 2, "observed_at": "2026-07-26T20:00:00",
        })
        result = db.get_accuracy("杭州")
        assert result["count"] == 1
        assert abs(result["mean_error"] - (2 / 3.0 - 0.4)) < 0.01
