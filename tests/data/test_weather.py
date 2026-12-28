"""Không dùng mạng. Tất cả dữ liệu kiểm thử bổ sung nằm trong thư mục tạm."""

import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import requests

from services import data_collector as dc
from services import data_processor as dp
from services import weather_api

HCM = (10.8231, 106.6297)
HANOI = (21.0285, 105.8542)
ROOT = Path(__file__).resolve().parents[2]
NOW = pd.Timestamp("2025-05-04T02:39:00Z")


def response(current=False):
    """Phản hồi thử, cố tình có cả giờ tương lai và ô trống."""
    times = [f"2025-05-04T{i:02}:00" for i in range(5)]
    values = {
        "time": times,
        "temperature_2m": [27, 28, 29, 30, 31],
        "relative_humidity_2m": [80, 81, 82, 83, 84],
        "rain": [0, 0, 0.3, 0.5, 0.4],
    }
    units = {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%", "rain": "mm"}
    data = {"utc_offset_seconds": 0, "hourly": values, "hourly_units": units}
    if current:
        units.update(showers="mm", precipitation_probability="%", weather_code="wmo code")
        values.update(
            showers=[0.0, 0.0, 0.1, 0.2, 0.0],
            precipitation_probability=[0, 40, 30, None, 90],
            weather_code=[1, 2, 3, 80, 95],
        )
        data["current_units"] = units.copy()
        data["current"] = {key: series[2] for key, series in values.items()}
        data["current"]["time"] = "2025-05-04T02:30"
    return data


class BundleTests(unittest.TestCase):
    def test_csv_matches_database_and_has_no_gaps(self):
        data = ROOT / "data"
        raw = pd.read_csv(data / "hcm.csv")
        self.assertEqual(raw.columns.tolist(), dp.COLUMNS)
        self.assertEqual(len(raw), 17544)
        expected = dp.normalize(raw)
        times = pd.date_range("2024-01-01", "2025-12-31 23:00", freq="h", tz="UTC")
        self.assertEqual(expected.Timestamp.tolist(), times.tolist())
        self.assertFalse(expected.isna().any().any())
        # Mở tệp đóng gói ở chế độ chỉ đọc.
        uri = (data / "weather.sqlite3").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT count(*) FROM weather_cache").fetchone()[0], 0)
            self.assertEqual(
                db.execute("SELECT DISTINCT latitude, longitude, source FROM weather").fetchall(),
                [(*HCM, dc.ARCHIVE_SOURCE)],
            )
            db_frame = pd.read_sql_query(
                "SELECT Timestamp, Temperature, Humidity, Pressure, WindSpeed, Rain, CloudCover "
                "FROM weather ORDER BY Timestamp",
                db,
            )
        pd.testing.assert_frame_equal(dp.normalize(db_frame), expected, check_exact=True)


class WeatherTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "weather.sqlite3"
        self.csv = Path(folder.name) / "input.csv"
        self.enterContext(patch.object(dc, "_now", return_value=NOW))
        self.request = self.enterContext(patch.object(weather_api.requests, "get"))
        self.request.return_value = Mock(status_code=200)
        self.request.return_value.json.return_value = response(True)

    def test_empty_and_location_isolation(self):
        dc.init_db(self.db)
        dc.init_db(self.db)
        empty = dc.read_frame(self.db, *HCM)
        self.assertTrue(empty.empty)
        self.assertEqual(empty.columns.tolist(), dp.COLUMNS)
        self.assertEqual(str(empty.Timestamp.dtype), "datetime64[ns, UTC]")
        self.assertEqual(dc.cached(self.db, *HCM), {})
        dc.current(self.db, *HCM)
        self.assertTrue(dc.read_frame(self.db, *HANOI).empty)
        self.assertEqual(dc.cached(self.db, *HANOI), {})
        with self.assertRaises(ValueError):
            dc.current(self.db, float("nan"), 101)

    def test_csv_offset_duplicate_bad_row_gap_future_and_roundtrip(self):
        self.csv.write_text(
            "Timestamp,Temperature,Humidity\n"
            "2025-05-04T02:00:00Z,29,90\n"
            "2025-05-04T07:00:00+07:00,27,80\n"
            "2025-05-04T00:00:00+00:00,99,70\n"
            "2025-05-04 00:00:00,28,85\n"
            "2025-05-04T02:30:00Z,31,65\n"
            "2025-05-04T03:00:00Z,30,65\n"
            "2025-05-04T01:00:00Z,NaN,65\n"
            "2025-05-04T02:00:00Z,27,101\n"
            "2025-05-04,26,80\n"
            "không có giờ,26,80\n",
            encoding="utf-8-sig",
        )
        stats = dc.import_csv(self.db, *HCM, self.csv)
        self.assertEqual(stats, {"rows": 2, "duplicates": 1, "missing": 7, "source": "CSV"})
        frame = dc.read_frame(self.db, *HCM)
        self.assertEqual(frame.Temperature.tolist(), [27, 29])
        self.assertTrue(frame.Rain.isna().all())
        self.assertEqual(frame.Timestamp.diff().iloc[1], pd.Timedelta(hours=2))
        again = dc.import_csv(self.db, *HCM, self.csv)
        self.assertEqual((again["rows"], again["duplicates"]), (0, 3))
        out = self.csv.with_name("out.csv")
        self.assertEqual(dc.export_csv(self.db, *HCM, out), 2)
        self.assertIn("T00:00:00+00:00", out.read_text(encoding="utf-8"))
        self.assertEqual(dc.import_csv(self.db, *HANOI, out)["missing"], 1)
        pd.testing.assert_frame_equal(dc.read_frame(self.db, *HANOI), frame)
        with self.assertRaises(ValueError):
            dc.export_csv(self.db, *HCM, self.db)

    def test_invalid_csv(self):
        for csv in (
            "Timestamp,Temperature\n2025-05-04T00:00Z,28\n",
            "Timestamp,Temperature,Humidity\n2025-05-04T03:00Z,28,80\n",
            "Timestamp,Temperature,Humidity\n2025-05-04T00:00Z,28,80,77\n",
            "",
        ):
            with self.subTest(csv=csv):
                self.csv.write_text(csv, encoding="utf-8")
                with self.assertRaises(ValueError):
                    dc.import_csv(self.db, *HCM, self.csv)
        self.assertTrue(dc.read_frame(self.db, *HCM).empty)

    def test_archive_ignores_later_hours_today_and_reports_missing(self):
        self.request.return_value.json.return_value = response()
        self.request.return_value.json.return_value["hourly"]["temperature_2m"][1] = None
        events = []
        stats = dc.collect(self.db, *HCM, "2025-05-04", "2025-05-04", lambda p, m: events.append(p))
        self.assertEqual(stats["rows"], 2)
        self.assertEqual(stats["missing"], 1)
        self.assertEqual(events, [0, 95, 100])
        self.assertEqual(self.request.call_args.args[0], weather_api.ARCHIVE)
        params = self.request.call_args.kwargs["params"]
        self.assertEqual(params["start_date"], params["end_date"])
        self.assertEqual(params["timezone"], "UTC")
        self.assertEqual(params["wind_speed_unit"], "kmh")
        self.assertEqual(dc.read_frame(self.db, *HCM).Temperature.tolist(), [27, 29])

    def test_cancel_and_network_error_do_not_commit_partial_results(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            dc.collect(self.db, *HCM, "2025-05-04", "2025-05-04", cancel=cancel)
        self.request.assert_not_called()
        cancel.clear()

        def on_progress(percent, message):
            if percent == 95:
                cancel.set()

        with self.assertRaises(InterruptedError):
            dc.collect(self.db, *HCM, "2025-05-04", "2025-05-04", on_progress, cancel)
        self.assertTrue(dc.read_frame(self.db, *HCM).empty)
        self.request.side_effect = [self.request.return_value, requests.Timeout()]
        with self.assertRaises(RuntimeError):
            dc.collect(self.db, *HCM, "2025-01-01", "2025-05-04")
        self.assertTrue(dc.read_frame(self.db, *HCM).empty)

    def test_invalid_range(self):
        for start, end in (
            ("bad date", "2025-01-01"),
            ("2025-02-01", "2025-01-01"),
            ("2025-05-04", "2025-05-05"),
            ("20250501", "2025-05-04"),
        ):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                dc.collect(self.db, *HCM, start, end)
        self.request.assert_not_called()

    def test_chunk_boundaries_are_inclusive_and_bad_chunk_does_not_commit(self):
        payload = response()
        payload["hourly"]["time"] = [
            time.replace("2025-05-04", "2025-05-03") for time in payload["hourly"]["time"]
        ]
        bad = response()
        del bad["hourly"]["relative_humidity_2m"]
        self.request.return_value.json.side_effect = [payload, bad, payload, response()]
        with patch.object(dc, "CHUNK_DAYS", 1):
            with self.assertRaises(ValueError):
                dc.collect(self.db, *HCM, "2025-05-03", "2025-05-04")
            self.assertTrue(dc.read_frame(self.db, *HCM).empty)
            result = dc.collect(self.db, *HCM, "2025-05-03", "2025-05-04")
        self.assertEqual((result["rows"], result["missing"]), (8, 19))
        params = [call.kwargs["params"] for call in self.request.call_args_list[-2:]]
        self.assertEqual(
            [(p["start_date"], p["end_date"]) for p in params],
            [("2025-05-03", "2025-05-03"), ("2025-05-04", "2025-05-04")],
        )

    def test_live_cache_forecast_separation_and_offline(self):
        data = dc.current(self.db, *HCM)
        self.assertEqual(data["current"]["Timestamp"], "2025-05-04T02:30:00+00:00")
        self.assertEqual(data, json.loads(json.dumps(data, allow_nan=False)))
        self.assertEqual(data["current"]["Rain"], 0.4)
        self.assertIsNone(data["current"]["Pressure"])
        self.assertEqual(len(data["forecast"]), 2)
        self.assertIsNone(data["forecast"][0]["RainProbability"])
        self.assertEqual(data["forecast"][1]["WeatherCode"], 95)
        self.assertEqual(data, dc.cached(self.db, *HCM))
        self.assertEqual(self.request.call_args.args[0], weather_api.FORECAST)
        self.assertIn("timeout", self.request.call_args.kwargs)
        self.assertGreaterEqual(self.request.call_args.kwargs["params"]["past_hours"], 72)
        self.request.side_effect = requests.ConnectionError()
        with self.assertRaises(RuntimeError):
            dc.current(self.db, *HCM)
        self.assertEqual(data, dc.cached(self.db, *HCM))
        self.assertEqual(dc.read_frame(self.db, *HCM).Temperature.tolist(), [27, 28, 29])

    def test_clock_skew_does_not_add_future_measurements(self):
        payload = self.request.return_value.json.return_value
        payload["current"]["time"] = "2025-05-04T01:45"
        dc.current(self.db, *HCM)
        self.assertEqual(len(dc.read_frame(self.db, *HCM)), 2)
        payload["current"]["time"] = "2025-05-04T03:30"
        dc.current(self.db, *HCM)
        with patch.object(dc, "_now", return_value=NOW + pd.Timedelta(days=1)):
            self.assertEqual(len(dc.read_frame(self.db, *HCM)), 3)

    def test_live_cannot_overwrite_archive(self):
        dc.current(self.db, *HCM)
        payload = response()
        payload["hourly"]["temperature_2m"][1] = 22
        self.request.return_value.json.return_value = payload
        stats = dc.collect(self.db, *HCM, "2025-05-04", "2025-05-04")
        self.assertEqual((stats["rows"], stats["duplicates"]), (0, 3))
        self.request.return_value.json.return_value = response(True)
        dc.current(self.db, *HCM)
        self.assertEqual(dc.read_frame(self.db, *HCM).Temperature.tolist(), [27, 22, 29])

    def test_optional_metadata_and_fractional_code(self):
        payload = self.request.return_value.json.return_value
        payload["daily"] = "TEST malformed"
        payload["current"]["weather_code"] = 95.5
        payload["current"]["is_day"] = 3
        result = dc.current(self.db, *HCM)
        self.assertIsNone(result["current"]["WeatherCode"])
        self.assertIsNone(result["sky"]["is_day"])
        self.assertEqual(result, dc.cached(self.db, *HCM))

    def test_bad_responses_do_not_replace_cache(self):
        saved = dc.current(self.db, *HCM)
        reply = self.request.return_value
        bad_unit = response(True)
        bad_unit["current_units"]["temperature_2m"] = "°F"
        bad_len = response(True)
        bad_len["hourly"]["time"].pop()
        bad_zone = response(True)
        bad_zone["utc_offset_seconds"] = 7 * 3600
        for value in (bad_unit, bad_len, bad_zone, {"error": True}, []):
            reply.json.return_value = value
            with self.assertRaises(ValueError):
                dc.current(self.db, *HCM)
        reply.status_code = 429
        with self.assertRaises(RuntimeError):
            dc.current(self.db, *HCM)
        self.assertEqual(dc.cached(self.db, *HCM), saved)


if __name__ == "__main__":
    unittest.main()
