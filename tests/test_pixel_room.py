import os
import unittest
from datetime import datetime, timedelta
from itertools import product

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from main import Window, make_app
from core.controller import Controller
from core.pixel_room import ROOMS, RoomPreferences, choose_room
from core.sky import VN
from services.logger import ActivityLog
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication


class RoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.log = ActivityLog(":memory:")
        self.addCleanup(self.log.close)
        self.ctrl = Controller(self.log)
        self.addCleanup(self.ctrl.timer.stop)
        self.ctrl.prefer("motion", False)
        self.w = Window(self.ctrl)
        self.w.resize(1366,768)
        self.w.show()
        self.app.processEvents()
        self.d = self.w.desktop.pages.dashboard
        self.p = self.w.mobile.pages.dashboard
        self.room = self.d.room.canvas
        self.m = self.ctrl.manager

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(15)

    def test_scene_priority_and_expiry(self):
        for hour, code, name in [(6,0,"sunrise"), (12,2,"day"), (14,0,"sunny"),
                                 (17,1,"sunset"), (18,45,"fog"), (22,1,"night"),
                                 (12,3,"fog"), (10,61,"rain"), (23,95,"rain_night")]:
            now = datetime(2026,1,1,hour,tzinfo=VN)
            weather = dict(current=dict(Timestamp=now.isoformat(),WeatherCode=code))
            self.assertEqual(choose_room(weather,now),name)
        self.assertEqual(choose_room(weather,now+timedelta(minutes=31)),"night")
        weather["sky"] = dict(sunrise=["2025-12-31T23:30"],sunset=["2026-01-01T10:15"])
        now = now.replace(hour=17,minute=20)
        weather["current"]["Timestamp"] = now.isoformat()
        self.assertEqual(choose_room(weather,now),"rain_night")

    def test_128_combinations(self):
        for name in ROOMS:
            self.ctrl.room.save("scene",name)
            images = set()
            for states in product((False,True),repeat=4):
                for i,value in enumerate(states,1):
                    self.m.set_device(i,value)
                self.assertEqual(self.room.states,states)
                self.assertEqual(self.p.room.canvas.states,states)
                self.assertEqual(self.room.scene,name)
                image = self.room.render_room(name,0).toImage()
                self.assertEqual((image.width(),image.height()),(590,332))
                images.add(hash(image.constBits().asstring(image.byteCount())))
            self.assertEqual(len(images),16)

    def test_commands_and_rain(self):
        self.d.chat.send("Bật quạt")
        self.d.chat.timer.stop()
        self.d.chat.respond()
        self.assertTrue(self.p.grid.cards[1].toggle.isChecked())
        self.p.grid.cards[3].toggle.click()
        self.assertTrue(self.ctrl.room.command("turn off the light"))
        self.assertFalse(self.ctrl.room.command("do not open window"))
        self.assertTrue(self.ctrl.room.command("Mở cửa sổ"))
        self.assertEqual(self.room.states,(True,False,False,True))
        self.ctrl.automation.select(2)
        self.ctrl.climate.api_state = "Online"
        self.ctrl.climate.weather = dict(current=dict(Timestamp=datetime.now(VN).isoformat(),WeatherCode=61))
        self.ctrl.climate.weatherUpdated.emit()
        self.assertEqual(self.room.states,(True,False,False,False))

    def test_preferences_motion_and_visibility(self):
        pref = self.ctrl.room
        pref.save("language","vi")
        pref.save("quality","high")
        pref.save("scene","night")
        restored = RoomPreferences(self.ctrl)
        self.assertEqual((restored.language,restored.quality,restored.scene),("vi","high","night"))
        self.ctrl.prefer("motion",True)
        self.m.set_all(True)
        pref.save("scene","rain")
        self.assertEqual(self.room.previous,"night")
        self.assertTrue(self.room.timer.isActive())
        a = self.room.render_room("rain",.1).toImage()
        QTest.qWait(500)
        self.assertNotEqual(a,self.room.render_room("rain",.45).toImage())
        self.assertIsNone(self.room.previous)
        self.assertTrue(all(self.room.states))
        self.d.room.switch.click()
        self.assertFalse(self.room.timer.isActive())
        self.w.resize(390,844)
        QTest.qWait(50)
        self.assertTrue(self.p.room.canvas.timer.isActive())
        bar = self.w.mobile.pages.widget(0).verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertFalse(self.p.room.canvas.timer.isActive())
        bar.setValue(0)
        pref.save("animation","off")
        self.assertFalse(self.p.room.canvas.timer.isActive())

    def test_auto_custom_auto_persists_and_recalculates_immediately(self):
        now = datetime.now(VN).replace(second=0, microsecond=0)
        snapshot = {
            "current": {
                "Timestamp": now.isoformat(),
                "WeatherCode": 61,
                "Temperature": 25.0,
                "Humidity": 80.0,
            },
            "sky": {"is_day": 1},
        }
        self.ctrl.climate.weather = snapshot
        self.ctrl.climate.api_state = "Online"
        self.ctrl.room.save("scene", "sunny")
        self.assertEqual(self.room.scene, "sunny")
        self.ctrl.room.select_custom("rain_night")
        self.assertEqual(self.room.scene, "rain_night")

        restored = RoomPreferences(self.ctrl)
        self.assertEqual((restored.mode, restored.custom_scene), ("custom", "rain_night"))

        self.ctrl.room.select_auto()
        expected = choose_room(snapshot, datetime.now(VN), self.ctrl.climate.city[1:])
        self.assertEqual(self.room.scene, expected)

        self.ctrl.climate.api_state = "Offline"
        self.ctrl.room.select_custom("sunny")
        self.ctrl.room.select_auto()
        self.assertEqual(
            self.room.scene,
            choose_room(snapshot, datetime.now(VN), self.ctrl.climate.city[1:]))
