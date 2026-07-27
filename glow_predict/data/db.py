"""SQLite 数据库模块 — 原始数据 + 预测结果 + 观测记录持久化。"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    forecast_run TEXT NOT NULL,
    forecast_target TEXT NOT NULL,
    forecast_hour INTEGER,
    hcc REAL,
    mcc REAL,
    lcc REAL,
    surface_pressure REAL,
    wind_u REAL,
    wind_v REAL,
    wind_speed REAL,
    precipitation REAL,
    humidity REAL,
    visibility REAL,
    aod550 REAL,
    hcc_grid TEXT,
    mcc_grid TEXT,
    lcc_grid TEXT
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    target_date TEXT NOT NULL,
    event_type TEXT NOT NULL,
    best_time TEXT,
    final_score REAL NOT NULL,
    score_hcc REAL,
    score_mcc REAL,
    score_boundary REAL,
    score_lcc REAL,
    score_clarity REAL,
    pressure_bonus REAL,
    wind_penalty REAL,
    rain_penalty REAL,
    factor_details TEXT,
    data_source TEXT,
    forecast_run TEXT
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    city TEXT NOT NULL,
    event_type TEXT NOT NULL,
    target_date TEXT,
    -- 结构化观测（0-3 离散值，NULL 表示未观测）
    obs_hcc INTEGER,
    obs_mcc INTEGER,
    obs_lcc INTEGER,
    obs_horizon INTEGER,
    obs_glow INTEGER,
    obs_wind INTEGER,
    obs_visibility INTEGER,
    -- 旧字段保留，可选
    actual_score REAL,
    actual_grade TEXT,
    notes TEXT,
    photo_path TEXT
);

CREATE INDEX IF NOT EXISTS idx_weather_city_time ON weather_records(city, forecast_target);
CREATE INDEX IF NOT EXISTS idx_predictions_city_date ON predictions(city, target_date, event_type);
CREATE INDEX IF NOT EXISTS idx_observations_city ON observations(city, observed_at);
"""


# 需要迁移的新列
_MIGRATION_COLS = [
    ("observations", "target_date", "TEXT"),
    ("observations", "obs_hcc", "INTEGER"),
    ("observations", "obs_mcc", "INTEGER"),
    ("observations", "obs_lcc", "INTEGER"),
    ("observations", "obs_horizon", "INTEGER"),
    ("observations", "obs_glow", "INTEGER"),
    ("observations", "obs_wind", "INTEGER"),
    ("observations", "obs_visibility", "INTEGER"),
]


class GlowDB:
    """晚霞预测数据库。"""

    def __init__(self, db_path: Path | str):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._migrate()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    def _migrate(self) -> None:
        """增量迁移：添加新字段到已有表。"""
        with self._conn() as conn:
            for table, col, col_type in _MIGRATION_COLS:
                try:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
                except sqlite3.OperationalError:
                    pass  # 列已存在

    # --- weather_records ---
    def save_weather(self, record: dict[str, Any]) -> int:
        record.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        for k in ("hcc_grid", "mcc_grid", "lcc_grid"):
            v = record.get(k)
            if isinstance(v, (list, tuple)):
                record[k] = json.dumps(list(v))

        keys = ", ".join(record.keys())
        placeholders = ", ".join("?" * len(record))
        with self._conn() as conn:
            cur = conn.execute(
                f"INSERT INTO weather_records ({keys}) VALUES ({placeholders})",
                tuple(record.values()),
            )
            return cur.lastrowid

    def get_weather_history(self, city: str, days: int = 7) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT * FROM weather_records
                   WHERE city = ? AND created_at >= datetime('now', ?)
                   ORDER BY created_at DESC""",
                (city, f"-{days} days"),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- predictions ---
    def save_prediction(self, record: dict[str, Any]) -> int:
        record.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        if isinstance(record.get("factor_details"), dict):
            record["factor_details"] = json.dumps(record["factor_details"], ensure_ascii=False)

        keys = ", ".join(record.keys())
        placeholders = ", ".join("?" * len(record))
        with self._conn() as conn:
            cur = conn.execute(
                f"INSERT INTO predictions ({keys}) VALUES ({placeholders})",
                tuple(record.values()),
            )
            return cur.lastrowid

    def get_predictions(self, city: str, days: int = 7) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT * FROM predictions
                   WHERE city = ? AND created_at >= datetime('now', ?)
                   ORDER BY created_at DESC""",
                (city, f"-{days} days"),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- observations ---
    def save_observation(self, record: dict[str, Any]) -> int:
        record.setdefault("observed_at", datetime.now(timezone.utc).isoformat())
        keys = ", ".join(record.keys())
        placeholders = ", ".join("?" * len(record))
        with self._conn() as conn:
            cur = conn.execute(
                f"INSERT INTO observations ({keys}) VALUES ({placeholders})",
                tuple(record.values()),
            )
            return cur.lastrowid

    def update_observation(self, obs_id: int, updates: dict[str, Any]) -> bool:
        """渐进更新观测记录（一问一答式，每答一项更新一次）。"""
        if not updates:
            return False
        sets = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [obs_id]
        with self._conn() as conn:
            cur = conn.execute(
                f"UPDATE observations SET {sets} WHERE id = ?",
                tuple(values),
            )
            return cur.rowcount > 0

    def get_observations(self, city: str, days: int | None = None) -> list[dict]:
        with self._conn() as conn:
            if days:
                rows = conn.execute(
                    """SELECT * FROM observations WHERE city = ? AND observed_at >= datetime('now', ?)
                       ORDER BY observed_at DESC""",
                    (city, f"-{days} days"),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM observations WHERE city = ? ORDER BY observed_at DESC",
                    (city,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_accuracy_by_factor(self, city: str | None = None) -> list[dict]:
        """各因子偏差矩阵（预测分 vs 观测值）。"""
        query = """
            SELECT
                p.target_date, p.event_type, p.final_score,
                p.score_hcc, p.score_mcc, p.score_boundary, p.score_lcc, p.score_clarity,
                w.hcc, w.mcc, w.lcc, w.aod550,
                o.obs_hcc, o.obs_mcc, o.obs_lcc, o.obs_horizon,
                o.obs_glow, o.obs_wind, o.obs_visibility
            FROM predictions p
            JOIN weather_records w ON p.forecast_run = w.forecast_run AND p.city = w.city
            JOIN observations o ON p.city = o.city AND DATE(p.target_date) = DATE(o.observed_at)
              AND p.event_type = o.event_type
        """
        params: tuple = ()
        if city:
            query += " WHERE p.city = ?"
            params = (city,)
        query += " ORDER BY p.target_date DESC"

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    # --- accuracy ---
    def get_accuracy(self, city: str | None = None) -> dict:
        """计算预测准确率（预测 vs 观测 obs_glow 归一化到 0-1）。"""
        query = """
            SELECT p.final_score, o.obs_glow,
                   ABS(p.final_score - o.obs_glow / 3.0) as error
            FROM predictions p
            JOIN observations o
              ON p.city = o.city
              AND p.event_type = o.event_type
              AND DATE(p.target_date) = DATE(o.observed_at)
            WHERE o.obs_glow IS NOT NULL
        """
        params: tuple = ()
        if city:
            query += " AND p.city = ?"
            params = (city,)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()

        if not rows:
            return {"count": 0, "mean_error": None, "accuracy": None}

        errors = [r["error"] for r in rows if r["error"] is not None]
        if not errors:
            return {"count": 0, "mean_error": None, "accuracy": None}
        return {
            "count": len(errors),
            "mean_error": sum(errors) / len(errors),
            "accuracy": 1 - sum(errors) / len(errors),
        }
