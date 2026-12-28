"""SQLite resides outside the source tree and PyInstaller extraction folder."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Event:
    time: datetime
    device_id: int
    name: str
    enabled: bool
    source: str = "Manual"
    reason: str = ""


class ActivityLog:
    def __init__(self, filename):
        self.path = str(filename)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=0.25)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, stamp TEXT, device INTEGER,
                name TEXT, enabled INTEGER);
            CREATE TABLE IF NOT EXISTS preferences(
                key TEXT PRIMARY KEY, value TEXT);
        """)

        columns = {r[1] for r in self.db.execute("PRAGMA table_info(events)")}
        with self.db:
            if "source" not in columns:
                self.db.execute("ALTER TABLE events ADD COLUMN source TEXT DEFAULT 'Manual'")
            if "reason" not in columns:
                self.db.execute("ALTER TABLE events ADD COLUMN reason TEXT DEFAULT ''")

    def get(self, key, default):
        row = self.db.execute("SELECT value FROM preferences WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def put(self, key, value):
        self.put_many({key: value})

    def put_many(self, values):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO preferences VALUES (?,?)", values.items())

    def record(self, events):
        # A group action is a single transaction. Store the name at event time.
        with self.db:
            self.db.executemany(
                "INSERT INTO events(stamp,device,name,enabled,source,reason) VALUES(?,?,?,?,?,?)",
                [(e.time.isoformat(), e.device_id, e.name, int(e.enabled), e.source, e.reason) for e in events],
            )

    def recent(self, limit=500, offset=0, device=None, source=None, since=None):
        conditions, params = [], []
        if device:
            conditions.append("device=?")
            params.append(device)
        if source:
            conditions.append("source=?")
            params.append(source)
        if since:
            conditions.append("julianday(stamp)>=julianday(?)")
            params.append(since.isoformat())
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        rows = self.db.execute(
            "SELECT stamp,device,name,enabled,source,reason FROM events"
            + where + " ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        return [Event(datetime.fromisoformat(t), i, n, bool(v), source, reason) for t, i, n, v, source, reason in rows]

    def close(self):
        self.db.close()
