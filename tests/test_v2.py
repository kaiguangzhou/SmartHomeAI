import unittest
import json
from pathlib import Path
from datetime import datetime
from core.sky import resolve, VN


class SkyTests(unittest.TestCase):
    def test_report_r2(self):
        from core.climate import report_r2
        rows = [{"x": 1, "pred_x": 1}, {"x": 3, "pred_x": 2}]
        self.assertEqual(report_r2(rows, "x"), 0.5)
        self.assertIsNone(report_r2(rows[:1], "x"))
        self.assertIsNone(report_r2([rows[0]] * 2, "x"))

    def test_kit(self):
        root = Path(__file__).resolve().parents[1]
        cases = root / "SmartHomeAI_Codex_Kit_v2/design/weather_test_cases.json"
        for case in json.loads(cases.read_text()):
            sky = dict(is_day=case["is_day"], sunrise=["2026-01-01T23:00"], sunset=["2026-01-02T11:00"])
            now = datetime.fromisoformat("2026-01-02T"+case["local_time"]).replace(tzinfo=VN)
            key = resolve(case["weather_code"], sky, now)
            self.assertEqual(key, case.get("expected_background", "cloudy_day" if case["is_day"] else "cloudy_night"))
            self.assertTrue((root / "assets/v2/backgrounds" / (key+".jpg")).exists())
        self.assertEqual(resolve(999, {}, override="Dark"), "cloudy_night")
        self.assertEqual(resolve(61, {}, override="Light"), "rain_day")
