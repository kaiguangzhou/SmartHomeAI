"""Regression tests with TEST weather, temporary SQLite and no network."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from core.climate import CITIES
from core.controller import Controller
from core.sky import VN, resolve
from main import make_app
from services import data_collector
from services.logger import ActivityLog


class AutomationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.log = ActivityLog(":memory:")
        self.addCleanup(self.log.close)
        self.ctrl = Controller(self.log)
        self.addCleanup(self.ctrl.timer.stop)
        self.c = self.ctrl.climate
        self.a = self.ctrl.automation
        self.m = self.ctrl.manager
        self.now = datetime.now(timezone.utc)
        self.c.api_state = "Online"
        self.c.weather = {
            "current": dict(Timestamp=self.now.isoformat(), Temperature=30, Humidity=75,
                            WeatherCode=95),
            "sky": {"is_day": 0},
        }
        self.c.folder = Path("TEST")
        self.c.prediction = {
            "input_time": self.now.isoformat(),
            "target_time": (self.now + timedelta(hours=1)).isoformat(),
            "Temperature": 32.0,
        }

    def refresh(self):
        self.c._done("API update", {"weather": self.c.weather}, "")

    def test_current_label_expires_with_the_background(self):
        self.assertEqual(self.c.interval, 10)
        self.assertEqual(self.c.source_label, "Current weather")
        stale = (self.now - timedelta(minutes=31)).isoformat()
        self.c.weather["updated"] = stale
        self.assertEqual(self.c.source_label, "Cached weather")
        self.c.weather["updated"] = self.now.isoformat()
        self.c.weather["current"]["Timestamp"] = stale
        self.assertEqual(self.c.source_label, "Cached weather")
        self.assertEqual(self.m.counts, (4, 0))

    def test_automatic_actions_only_on_successful_weather_update(self):
        self.m.set_device(4, True)
        self.refresh()
        self.a.select(2)
        self.c._done("Export CSV", {"message": "Exported"}, "")
        self.c._done("Train Model", None, "Stopped")
        self.assertTrue(self.m.devices[4].enabled)
        self.assertFalse(self.m.devices[2].enabled)
        self.c._done("API update", None, "TEST timeout")
        self.assertEqual(self.a.pending(), [])
        self.assertTrue(self.m.devices[4].enabled)
        self.refresh()
        self.assertFalse(self.m.devices[4].enabled)
        self.assertTrue(self.m.devices[2].enabled)
        self.refresh()
        self.assertEqual([e.source for e in self.log.recent()], ["Auto", "Auto", "Manual"])
        self.m.set_device(2, True)
        self.assertEqual(self.a.mode, 0)
        self.assertEqual(len(self.log.recent()), 3)

    def test_failed_prediction_cannot_drive_devices(self):
        self.a.select(2)
        self.c._done("Predict Weather", None, "TEST missing model")
        self.assertIsNone(self.c.prediction)
        self.assertTrue(self.c.model_error)
        self.refresh()
        self.assertFalse(self.m.devices[2].enabled)

    def test_recommendation_rechecks_observation_at_apply(self):
        self.a.select(1)
        self.assertTrue(self.a.pending())
        self.c.weather["current"]["Timestamp"] = (self.now - timedelta(minutes=46)).isoformat()
        self.assertEqual(self.c.source_label, "Cached weather")
        self.a.apply()
        self.assertFalse(self.log.recent())

    def test_hysteresis_and_invalid_forecasts(self):
        self.a.select(2)
        for t, active in [(27.5, []), (28, [1]), (27, [1]), (26.9, []), (32, [2]),
                          (31.1, [2]), (30.9, [1]), (25, [])]:
            self.c.prediction["Temperature"] = t
            self.refresh()
            self.assertEqual([i for i, d in self.m.devices.items() if d.enabled], active)
        for delta in (0, 2):
            self.c.prediction.update(Temperature=35,
                target_time=(self.now + timedelta(hours=delta)).isoformat())
            self.refresh()
            self.assertEqual(self.m.counts, (4, 0))

    def test_preferences_bad_values_and_read_only_database(self):
        self.log.put_many({"location": "{", "minutes": "-1", "ac_limit": "bad",
                           "theme": "unsupported"})
        other = Controller(self.log)
        other.timer.stop()
        self.assertEqual((other.climate.city, other.climate.interval), (CITIES[0], 30))
        self.assertEqual(other.automation.rules, (28, 32, False))
        self.assertEqual(other.theme, "Auto")
        self.a.select(2)
        self.c.configure(self.c.city, 60)
        self.assertEqual(self.a.mode, 2)
        self.log.db.execute("PRAGMA query_only = ON")
        self.c.configure(CITIES[1], 15)
        self.assertTrue(self.c.failed)
        self.assertEqual((self.c.city, self.c.interval), (CITIES[0], 60))

    def test_unavailable_model_blocks_only_cooling(self):
        self.m.set_device(4, True)
        self.c.folder = None
        self.a.rules = (28, 32, True)
        self.a.select(1)
        self.a.apply()
        self.assertEqual([i for i, d in self.m.devices.items() if d.enabled], [3])


class WeatherRecoveryTests(unittest.TestCase):
    def test_solar_metadata_and_offset(self):
        now = datetime(2026, 1, 2, 6, 0, tzinfo=VN)
        for broken in (3, ["bad"], None, [None], [False]):
            self.assertEqual(resolve(0, {"is_day": 1, "sunrise": broken}, now), "sunny_day")
        sky = {"sunrise": ["2026-01-02T06:00:00+07:00"]}
        self.assertEqual(resolve(0, sky, now), "sunrise")
        self.assertEqual(resolve(95, sky, now), "storm_day")

    def test_bad_cache_preserves_stored_weather(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "weather.db"
            data_collector.init_db(db)
            with sqlite3.connect(db) as conn:
                for payload in ["{", "null", json.dumps({"current": None}), json.dumps({
                    "updated": "2026-01-01T00:00:00+00:00",
                    "current": {"Temperature": "bad", "Humidity": 50, "Timestamp": "NaT"}})]:
                    conn.execute("INSERT OR REPLACE INTO weather_cache VALUES (1, 2, ?)", (payload,))
                    conn.commit()
                    self.assertEqual(data_collector.cached(db, 1, 2), {})
                    self.assertEqual(conn.execute("SELECT payload FROM weather_cache").fetchone()[0], payload)
            conn.close()

    def test_old_activity_log_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.db"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, stamp TEXT, "
                       "device INTEGER, name TEXT, enabled INTEGER)")
            db.execute("INSERT INTO events VALUES (1,'2025-01-01T00:00:00+00:00',1,'Fan',1)")
            db.commit()
            db.close()
            log = ActivityLog(path)
            try:
                self.assertEqual(log.recent()[0].source, "Manual")
                self.assertEqual(log.recent()[0].name, "Fan")
            finally:
                log.close()
