import os
import unittest
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from core.controller import Controller
from core.sky import VN
from main import make_app
from services.logger import ActivityLog


class AssistantV3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = make_app([])

    def setUp(self):
        self.ctrl = Controller(ActivityLog(":memory:"))
        self.addCleanup(self.ctrl.log.close)
        self.addCleanup(self.ctrl.timer.stop)
        self.bot = self.ctrl.assistant
        self.now = datetime(2026, 6, 1, 10, 0, tzinfo=VN)
        self.ctrl.room.save("language", "en")

    def test_multi_action_skips_only_negated_clause(self):
        reply = self.bot.reply("turn on fan and light", self.now)
        self.assertIn("Done", reply)
        self.assertTrue(self.ctrl.manager.devices[1].enabled)
        self.assertTrue(self.ctrl.manager.devices[3].enabled)

        self.ctrl.manager.set_device(4, True)
        before = [d.enabled for d in self.ctrl.manager.devices.values()]
        self.bot.reply("turn off fan and do not close the window", self.now)
        self.assertEqual([d.enabled for d in self.ctrl.manager.devices.values()], [False, *before[1:]])

    def test_context_resolves_device_follow_up(self):
        self.bot.reply("turn on fan", self.now)
        self.bot.reply("turn it off", self.now)
        self.assertFalse(self.ctrl.manager.devices[1].enabled)

    def test_relax_offer_requires_confirmation_and_expires(self):
        self.ctrl.room.save("language", "vi")
        response = self.bot.reply("Hôm nay mệt quá", self.now)
        self.assertIn("Thư giãn", response)
        self.assertEqual(self.ctrl.manager.counts[1], 0)
        self.bot.reply("Ừ, bật giúp tôi", self.now + timedelta(seconds=20))
        self.assertEqual(tuple(d.enabled for d in self.ctrl.manager.devices.values()),
                         tuple(self.ctrl.scenes.presets[2]))
        self.ctrl.manager.set_all(False)
        self.bot.reply("Hôm nay mệt quá", self.now)
        self.bot.reply("Ừ, bật giúp tôi", self.now + timedelta(minutes=6))
        self.assertEqual(self.ctrl.manager.counts[1], 0)

    def test_independent_action_cases(self):
        cases = [
            ("mo quat nhe", (True, False, False, False)),
            ("Bật quạt nhưng đừng bật điều hòa", (True, False, False, False)),
            ("bật đèn, mở cửa sổ", (False, False, True, True)),
            ("bat dh va den", (False, True, True, False)),
            ("Đừng bật đèn", (False, False, False, False)),
            ("can you turn on the AC, but do not open the window", (False, True, False, False)),
            ("bật quạt và mở thiết bị lạ", (False, False, False, False)),
            ("Mình buồn quá", (False, False, False, False)),
            ("Cho mình gợi ý món ăn", (False, False, False, False)),
            ("Không muốn bật quạt", (False, False, False, False)),
            ("turn on the fan and switch on the light", (True, False, True, False)),
            ("mở cửa sổ rồi bật máy lạnh", (False, True, False, True)),
        ]
        successes = 0
        for phrase, expected in cases:
            self.ctrl.manager.set_all(False)
            with self.subTest(phrase=phrase):
                self.bot.reply(phrase, self.now)
                actual = tuple(d.enabled for d in self.ctrl.manager.devices.values())
                successes += actual == expected
                self.assertEqual(actual, expected)
        print(f"Assistant action accuracy: {successes}/{len(cases)}")

    def test_shared_app_actions(self):
        self.bot.reply("đổi sang tiếng Việt", self.now)
        self.assertEqual(self.ctrl.room.language, "vi")
        self.bot.reply("tắt animation", self.now)
        self.assertEqual(self.ctrl.room.animation, "off")
        self.bot.reply("bật tự động hóa", self.now)
        self.assertEqual(self.ctrl.automation.mode, 2)
        self.bot.reply("chuyển phòng Pixel sang mưa đêm", self.now)
        self.assertEqual((self.ctrl.room.mode, self.ctrl.room.custom_scene), ("custom", "rain_night"))
        self.assertEqual(self.ctrl.automation.mode, 2)
        self.bot.reply("chuyển phòng Pixel sang Auto", self.now)
        self.assertEqual(self.ctrl.room.mode, "auto")
        self.bot.reply("mở trang dự báo AI", self.now)
        self.assertEqual(self.ctrl.page, 3)

    def test_scheduled_command_and_reminder_keep_original_text(self):
        self.ctrl.manager.set_device(1, True)
        notices = []
        self.bot.notice.connect(notices.append)
        self.bot.reply("in 5 minutes turn off fan", self.now)
        self.bot.reply("nhắc sau 1 phút uống nước", self.now)
        self.bot.check(self.now + timedelta(minutes=1))
        self.assertTrue(any("uống nước" in item for item in notices))
        self.assertTrue(self.ctrl.manager.devices[1].enabled)
        self.bot.check(self.now + timedelta(minutes=6))
        self.assertFalse(self.ctrl.manager.devices[1].enabled)

    def test_forecast_uses_hourly_rows_and_local_daypart(self):
        today = self.now.date()
        tomorrow = today + timedelta(days=1)
        self.ctrl.climate.weather = {
            "updated": self.now.isoformat(),
            "forecast": [
                {"Timestamp": datetime.combine(today, datetime.min.time(), VN).replace(hour=15).isoformat(),
                 "Temperature": 26.0, "RainProbability": 10, "Rain": 0, "WeatherCode": 1},
                {"Timestamp": datetime.combine(today, datetime.min.time(), VN).replace(hour=17).isoformat(),
                 "Temperature": 25.0, "RainProbability": 70, "Rain": 0.4, "WeatherCode": 61},
                {"Timestamp": datetime.combine(today, datetime.min.time(), VN).replace(hour=19).isoformat(),
                 "Temperature": 24.0, "RainProbability": 55, "Rain": 0.2, "WeatherCode": 61},
                {"Timestamp": datetime.combine(tomorrow, datetime.min.time(), VN).replace(hour=12).isoformat(),
                 "Temperature": 27.0, "RainProbability": 5, "Rain": 0, "WeatherCode": 1},
                {"Timestamp": datetime.combine(tomorrow, datetime.min.time(), VN).replace(hour=18).isoformat(),
                 "Temperature": 25.0, "RainProbability": 20, "Rain": 0, "WeatherCode": 2},
            ],
        }
        rain = self.bot.reply("when will it rain this afternoon", self.now)
        self.assertIn("17:00", rain)
        tomorrow_summary = self.bot.reply("weather tomorrow", self.now)
        self.assertIn("25.0–27.0 °C", tomorrow_summary)

        self.ctrl.climate.api_state = "Cached"
        offline = self.bot.reply("weather tomorrow", self.now)
        self.assertIn("Cached data updated", offline)


if __name__ == "__main__":
    unittest.main()
