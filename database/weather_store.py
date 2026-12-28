"""Mỗi thao tác dùng một kết nối SQLite riêng cho luồng đang xử lý."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import pandas as pd

LIVE_SOURCE = "Open-Meteo Forecast"
SCHEMA = """
CREATE TABLE IF NOT EXISTS weather (
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    Timestamp TEXT NOT NULL,
    Temperature REAL NOT NULL,
    Humidity REAL NOT NULL CHECK(Humidity BETWEEN 0 AND 100),
    Pressure REAL,
    WindSpeed REAL,
    Rain REAL,
    CloudCover REAL,
    source TEXT NOT NULL,
    PRIMARY KEY (latitude, longitude, Timestamp)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS weather_cache (
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (latitude, longitude)
) WITHOUT ROWID;
"""


@contextmanager
def connection(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as conn:
        conn.executescript(SCHEMA)
        with conn:
            yield conn


def load(path, coords):
    with connection(path) as conn:
        return pd.read_sql_query(
            """SELECT Timestamp, Temperature, Humidity, Pressure, WindSpeed, Rain, CloudCover
               FROM weather WHERE latitude=? AND longitude=? ORDER BY Timestamp""",
            conn,
            params=coords,
        )


def cached(path, coords):
    with connection(path) as conn:
        row = conn.execute(
            "SELECT payload FROM weather_cache WHERE latitude=? AND longitude=?", coords
        ).fetchone()
    return json.loads(row[0]) if row else {}


def save(path, coords, frame, source, *, snapshot=None, cancel=None):
    """Ghi trọn gói, ưu tiên dữ liệu lưu trữ dài hạn hơn ước tính giờ gần nhất."""
    # NaN của các trường tuỳ chọn được sqlite3 lưu thành NULL.
    records = (
        (*coords, stamp.isoformat(), *values, source, LIVE_SOURCE)
        for stamp, *values in frame.itertuples(index=False, name=None)
    )
    count_sql = "SELECT count(*) FROM weather WHERE latitude=? AND longitude=?"
    with connection(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        before = conn.execute(count_sql, coords).fetchone()[0]
        conn.executemany(
            """INSERT INTO weather VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(latitude,longitude,Timestamp) DO UPDATE SET
                 Temperature=excluded.Temperature, Humidity=excluded.Humidity,
                 Pressure=excluded.Pressure, WindSpeed=excluded.WindSpeed,
                 Rain=excluded.Rain, CloudCover=excluded.CloudCover, source=excluded.source
               WHERE weather.source=?""",
            records,
        )
        inserted = conn.execute(count_sql, coords).fetchone()[0] - before
        if snapshot is not None:
            conn.execute(
                "INSERT OR REPLACE INTO weather_cache VALUES (?,?,?)",
                (*coords, json.dumps(snapshot, ensure_ascii=False, allow_nan=False)),
            )
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Đã huỷ thu thập, giữ nguyên dữ liệu.")
    return inserted
