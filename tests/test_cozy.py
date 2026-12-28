import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest
from unittest.mock import patch
from datetime import datetime,timedelta
from core.controller import Controller
from core.assistant import Assistant
from core.pixel_room import choose_room,ROOMS
from core.sky import VN
from services.logger import ActivityLog
from widgets.theme import ThemeManager
from main import make_app
from PyQt5.QtWidgets import QApplication
from PyQt5.QtWidgets import QMessageBox
from ui.pages import Settings


class CozyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.c = Controller(ActivityLog(":memory:"))
        self.addCleanup(self.c.log.close)
        self.addCleanup(self.c.timer.stop)
        self.bot = Assistant(self.c)
        self.now = datetime.now(VN)

    def test_intents_and_schedule(self):
        bot,now = self.bot,self.now
        events = []
        bot.notice.connect(events.append)
        bot.reply("Hãy bật quạt giúp mình",now)
        bot.reply("do not turn off fan",now)
        self.assertTrue(self.c.manager.devices[1].enabled)
        bot.reply("in 5 minutes turn off fan",now)
        bot.reply("nhắc sau 1 phút uống nước",now)
        bot.check(now+timedelta(minutes=1))
        self.assertIn("uống nước",events[0])
        self.assertTrue(self.c.manager.devices[1].enabled)
        bot.check(now+timedelta(minutes=6))
        self.assertFalse(self.c.manager.devices[1].enabled)
        bot.reply("đặt ngưỡng quạt 27 máy lạnh 31",now)
        self.assertEqual(self.c.automation.rules[:2],(27,31))

    def test_rain_rule(self):
        self.c.manager.set_device(4,True)
        self.bot.reply("đóng cửa khi mưa",self.now)
        self.assertTrue(self.c.manager.devices[4].enabled)
        self.c.climate.api_state = "Online"
        self.c.climate.weather = {"current":{"Timestamp":self.now.isoformat(),"WeatherCode":63}}
        self.c.climate.weatherUpdated.emit()
        self.assertFalse(self.c.manager.devices[4].enabled)

    def test_solar_and_palette(self):
        self.assertEqual(set(ROOMS),set(ThemeManager.palettes))
        for hour in range(12,24):
            self.assertNotEqual(choose_room({},self.now.replace(hour=hour),(10.82,106.63)),"sunrise")

    def test_reset_settings_requires_confirmation(self):
        settings = Settings(self.c, False)
        with patch("ui.pages.QMessageBox.question", return_value=QMessageBox.No) as confirm:
            settings.reset_defaults()
        confirm.assert_called_once()
        self.assertFalse(self.c.climate.busy)
        settings.deleteLater()
