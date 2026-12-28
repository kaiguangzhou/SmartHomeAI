"""Backdrop decisions never depend on forecast rows or control logic."""
import unittest
from datetime import datetime, timedelta
from core.sky import VN, Scene, scene_for


class SkySceneTests(unittest.TestCase):
    def setUp(self):
        self.day = datetime(2026, 1, 2, tzinfo=VN)
        self.sun = dict(sunrise=["2026-01-01T23:00", "2026-01-02T23:11"],
                        sunset=["2026-01-02T11:00", "2026-01-03T11:09"])

    def scene(self, clock, code=0, sky=None, minutes_old=0, **values):
        now = self.day + timedelta(minutes=clock)
        stamp = (now - timedelta(minutes=minutes_old)).isoformat()
        row = dict(Timestamp=stamp, WeatherCode=code, **values)
        return scene_for(dict(sky=self.sun if sky is None else sky, current=row, updated=stamp,
                              forecast=[dict(WeatherCode=95, Rain=4)]), now)

    def test_solar_phase_in_local_time(self):
        for minutes, phase in [(329, "night"), (330, "dawn"), (404, "dawn"),
                               (405, "day"), (1034, "day"), (1035, "sunset"),
                               (1109, "sunset"), (1110, "night"), (1440, "night"),
                               (1440+335, "night"), (1440+342, "dawn")]:
            with self.subTest(minutes=minutes):
                self.assertEqual(self.scene(minutes).phase, phase)
                self.assertEqual(self.scene(minutes, 63).phase, phase)

    def test_clear_despite_forecast(self):
        self.assertEqual(self.scene(720, 0, RainProbability=100), Scene("day"))
        self.assertEqual(self.scene(1320, 1, RainProbability=90), Scene("night"))
        self.assertEqual(self.scene(720, None, Rain=5), Scene("day"))
        self.assertEqual(self.scene(720, 90), Scene("day"))
        self.assertEqual(self.scene(720, 61, Showers=4), Scene("day", "rain", 3))
        self.assertEqual(self.scene(1320, 61), Scene("night", "rain", 1))

    def test_wmo_groups(self):
        for effect, codes in [("cloud", (2, 3)), ("fog", (45, 48)),
                              ("snow", (71, 73, 75, 77, 85, 86)),
                              ("drizzle", (51, 53, 55, 56, 57)),
                              ("storm", (95, 96, 97, 99)),
                              ("rain", (61, 63, 65, 66, 67, 80, 81, 82))]:
            for code in codes:
                self.assertEqual(self.scene(720, code).effect, effect)
        self.assertLess(self.scene(720, 2, CloudCover=30).strength,
                        self.scene(720, 3, CloudCover=98).strength)

    def test_expiration_and_local_fallback(self):
        sky = {"is_day": 0, "sunrise": ["bad", 0]}
        self.assertEqual(self.scene(720, 61, sky, 30), Scene("night", "rain", 1))
        self.assertEqual(self.scene(720, 61, sky, 31), Scene("day"))
        self.assertEqual(self.scene(720, 95, sky, -1), Scene("day"))
        self.assertEqual(self.scene(345, 95, self.sun, 31), Scene("dawn"))
        for clock, phase in ((329,"night"), (330,"dawn"), (390,"day"),
                             (1020,"sunset"), (1110,"night")):
            self.assertEqual(scene_for({}, self.day+timedelta(minutes=clock)), Scene(phase))
        old = self.day-timedelta(hours=1)
        snapshot = dict(current=dict(Timestamp=self.day.isoformat(), WeatherCode=61), updated=old.isoformat())
        self.assertEqual(scene_for(snapshot, self.day), Scene("night"))
