"""Use real Qt event delivery and an isolated database. Can run without a display."""

import os
import unittest
from itertools import combinations

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QAbstractAnimation, Qt, QTimer
from PyQt5.QtTest import QSignalSpy, QTest
from PyQt5.QtWidgets import QApplication

from core.controller import Controller
from main import Window, make_app
from services.logger import ActivityLog
from widgets.drawing import ASSETS, vector


def click(widget):
    QTest.mouseClick(widget, Qt.LeftButton)
    QApplication.processEvents()


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.log = ActivityLog(":memory:")
        self.ctrl = Controller(self.log)
        self.m = self.ctrl.manager
        self.w = Window(self.ctrl)
        self.w.resize(1280, 800)
        self.w.show()
        self.app.processEvents()
        self.desktop, self.mobile = self.w.desktop, self.w.mobile
        self.d = self.desktop.pages.dashboard
        self.p = self.mobile.pages.dashboard

    def tearDown(self):
        self.ctrl.timer.stop()
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(15)
        self.log.close()

    def test_application_branding(self):
        from PyQt5.QtGui import QIcon
        from branding import APP_NAME, ICON
        self.assertEqual(self.app.applicationDisplayName(), APP_NAME)
        self.assertTrue(self.w.windowTitle().startswith(APP_NAME))
        for icon in (QIcon(str(ICON)), self.app.windowIcon(), self.w.windowIcon()):
            self.assertEqual(sorted((s.width(), s.height()) for s in icon.availableSizes()),
                             [(n, n) for n in (16, 32, 48, 64, 128, 256)])
            for size in icon.availableSizes():
                image = icon.pixmap(size).toImage()
                self.assertFalse(image.isNull())
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                self.assertGreater(image.pixelColor(image.width()//2, image.height()//2).alpha(), 0)

    def test_all_icons_are_loadable(self):
        for f in (ASSETS / "icons").glob("*.svg"):
            self.assertTrue(vector(f.stem, None).isValid(), f.stem)

    def test_click_each_toggle(self):
        for i in range(1, 5):
            click(self.d.grid.cards[i].toggle)
            for view in [self.p, self.d]:
                self.assertTrue(view.grid.cards[i].toggle.isChecked())
                self.assertEqual(
                    view.count.text(),
                    "Devices   1/4 active" if view.phone else "Devices  ·  1/4 on",
                )
                self.assertEqual(view.count.toolTip(), "3 inactive")
            click(self.d.grid.cards[i].toggle)
            self.assertFalse(self.m.devices[i].enabled)
        self.assertEqual(len(self.log.recent()), 8)

    def test_switch_modes_both_ways(self):
        click(self.d.grid.cards[1].toggle)
        click(self.d.grid.cards[2].toggle)
        click(self.desktop.nav.mode)
        self.assertTrue(self.w.phone)
        self.assertTrue(self.mobile.isVisible())
        self.assertEqual(self.m.counts, (4, 2))
        click(self.p.actions.on)
        self.assertEqual(self.m.counts, (4, 4))
        self.assertEqual(len(self.log.recent()), 4)
        click(self.mobile.header.action)
        self.assertFalse(self.w.phone)
        self.assertTrue(all(card.toggle.isChecked() for card in self.d.grid.cards.values()))
        click(self.d.actions.off)
        self.assertEqual(self.m.counts, (4, 0))
        self.assertEqual(len(self.log.recent()), 8)

    def test_navigation_and_settings(self):
        click(self.desktop.nav.buttons[1])
        click(self.desktop.pages.devices.rows[4].toggle)
        self.assertTrue(self.p.grid.cards[4].toggle.isChecked())
        click(self.desktop.nav.buttons[0])
        click(self.d.recent.open)
        self.assertEqual(self.desktop.pages.history.list.count(), 1)
        click(self.desktop.header.action)
        self.assertEqual(self.ctrl.page, 5)
        click(self.desktop.pages.settings.options["clock24"])
        self.assertFalse(self.mobile.pages.settings.options["clock24"].isChecked())
        self.assertEqual(self.log.get("clock24", ""), "0")
        click(self.desktop.pages.settings.mode)
        self.assertEqual(self.mobile.pages.currentIndex(), 5)
        for button, page in zip(self.mobile.nav.buttons, self.mobile.nav.page_ids):
            click(button)
            self.assertEqual(self.desktop.pages.currentIndex(), page)
            self.assertEqual(self.mobile.pages.currentIndex(), page)

    def test_rename_dialog(self):
        def type_name():
            dialog = self.app.activeModalWidget()
            dialog.field.setText("Đèn đọc sách")
            click(dialog.ok)

        QTimer.singleShot(30, type_name)
        click(self.d.grid.cards[1].edit)
        self.assertEqual(self.p.grid.cards[1].device.name, "Đèn đọc sách")
        self.assertEqual(self.desktop.pages.devices.rows[1].title.toolTip(), "Đèn đọc sách")

    def test_animation_and_keyboard(self):
        fan = self.d.grid.cards[1]
        QTest.keyClick(fan.toggle, Qt.Key_Space)
        QTest.qWait(310)
        self.assertEqual(fan.toggle.progress, 1)
        self.assertEqual(fan.level, 1)
        self.assertEqual(fan.spin.state(), QAbstractAnimation.Running)
        self.assertGreater(fan.angle, 0)
        self.assertFalse(self.w.curtain.isVisible())
        self.ctrl.prefer("motion", False)
        self.assertEqual(fan.spin.state(), QAbstractAnimation.Stopped)
        self.assertEqual(fan.angle, 0)
        self.assertTrue(self.m.devices[1].enabled)
        click(fan.toggle)
        self.assertEqual(fan.toggle.progress, 0)

    def test_only_visible_fan_spins(self):
        click(self.d.grid.cards[1].toggle)
        click(self.desktop.nav.buttons[1])
        row = self.desktop.pages.devices.rows[1]
        self.assertEqual(row.spin.state(), QAbstractAnimation.Running)
        self.assertEqual(self.d.grid.cards[1].spin.state(), QAbstractAnimation.Stopped)
        click(row.toggle)
        self.assertEqual(row.spin.state(), QAbstractAnimation.Stopped)
        self.assertFalse(self.p.grid.cards[1].toggle.isChecked())

    def test_rapid_changes(self):
        for _ in range(9):
            click(self.d.grid.cards[3].toggle)
        click(self.d.actions.off)
        click(self.d.actions.on)
        QTest.qWait(320)
        self.assertTrue(all(card.toggle.progress == 1 for card in self.d.grid.cards.values()))
        self.assertTrue(all(card.level == 1 for card in self.d.grid.cards.values()))
        self.assertEqual(len(self.log.recent()), 14)

    def test_history_paging(self):
        for i in range(28):
            self.m.set_all(i % 2 == 0)
        click(self.d.recent.open)
        history = self.desktop.pages.history
        self.assertEqual(history.list.count(), 100)
        click(history.more)
        self.assertEqual(history.list.count(), 112)
        self.assertFalse(history.more.isVisible())

    def test_automation_and_background_sync(self):
        from datetime import datetime, timezone, timedelta
        a, c = self.ctrl.automation, self.ctrl.climate
        d, m = self.desktop.pages, self.mobile.pages
        d.settings.set_theme("Dark")
        self.assertEqual(m.settings.theme.currentIndex(), 2)
        self.ctrl.navigate(7)
        d.rules.night.setChecked(True)
        d.rules.save()
        self.assertTrue(m.rules.night.isChecked())
        now = datetime.now(timezone.utc)
        c.api_state = "Online"
        c.weather = {"current": {"Timestamp": now.isoformat(), "WeatherCode": 95},
                     "sky": {"is_day": 0}}
        self.m.set_device(4, True)
        a.select(1)
        self.assertTrue(self.m.devices[4].enabled)
        click(d.rules.apply)
        self.assertFalse(self.m.devices[4].enabled)
        self.assertTrue(self.m.devices[3].enabled)
        self.assertEqual(self.log.recent()[0].source, "Suggested")
        c.folder = "TEST"
        c.prediction = dict(input_time=now.isoformat(), Temperature=32,
                            target_time=(now + timedelta(hours=1)).isoformat())
        a.select(2)
        self.assertEqual(m.rules.mode.currentIndex(), 2)
        self.assertFalse(self.m.devices[2].enabled)
        a.evaluate()
        self.assertTrue(self.m.devices[2].enabled)
        self.assertEqual(self.log.recent()[0].source, "Auto")
        self.assertIn("LSTM", self.log.recent()[0].reason)
        self.ctrl.navigate(6)
        d.history.source.setCurrentIndex(d.history.source.findData("Auto"))
        d.history.period.setCurrentIndex(1)
        self.assertEqual(d.history.list.count(), 1)
        d.history.device.setCurrentIndex(1)
        self.assertEqual(d.history.list.count(), 0)
        d.history.device.setCurrentIndex(0)
        d.history.source.setCurrentIndex(d.history.source.findData("Suggested"))
        self.assertEqual(d.history.list.count(), 2)
        c.prediction["Temperature"] = 31.5
        a.evaluate()
        self.assertEqual(len(self.log.recent()), 4)
        c.prediction["Temperature"] = 28
        a.evaluate()
        self.assertFalse(self.m.devices[2].enabled)
        self.assertTrue(self.m.devices[1].enabled)
        self.m.set_all(False)
        self.assertEqual(a.mode, 0)
        c.folder = None
        self.assertFalse(any(i in (1, 2) for i, *_ in a.pending()))
        c.weather["current"]["Timestamp"] = (now - timedelta(hours=1)).isoformat()
        self.assertFalse(a.pending())
        c.weather["current"]["Timestamp"] = "invalid"
        self.assertFalse(a.pending())

    def test_airflow_rotor_and_window_frames(self):
        self.m.set_all(True)
        QTest.qWait(315)
        cards = self.d.grid.cards
        for i in (1, 2):
            panel = cards[i]
            self.assertEqual(panel.spin.state(), QAbstractAnimation.Running)
            panel.spin.pause()
            panel.angle = 15
            image = panel.grab().toImage()
            panel.angle = 92
            self.assertNotEqual(image, panel.grab().toImage())
            panel.spin.resume()
        window = cards[4]
        opened = window.grab().toImage()
        self.m.set_device(4, False)
        window.light.pause()
        window.level = 0.5
        mid = window.grab().toImage()
        window.light.resume()
        QTest.qWait(315)
        self.assertNotEqual(mid, opened)
        self.assertNotEqual(mid, window.grab().toImage())
        self.ctrl.prefer("motion", False)
        for i in (1, 2):
            self.assertEqual(cards[i].spin.state(), QAbstractAnimation.Stopped)
        self.assertFalse(self.w.frames.isActive())

    def test_mobile_scroll_stops_offscreen_animation(self):
        self.w.resize(390, 844)
        QTest.qWait(50)
        self.m.set_all(True)
        bar = self.mobile.pages.widget(0).verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        for value in (bar.maximum(), 0):
            bar.setValue(value)
            QTest.qWait(25)
            for i in (1, 2):
                panel = self.p.grid.cards[i]
                self.assertEqual(panel.spin.state(), QAbstractAnimation.Stopped if value
                                 else QAbstractAnimation.Running)
        click(self.p.mode)
        self.assertEqual(self.ctrl.page, 7)

    def test_hourly_forecast_and_chart_probe(self):
        from PyQt5.QtCore import QPointF
        c = self.ctrl.climate
        # TEST data is local to this in-memory controller.
        c.weather = {"forecast": [
            {"Timestamp": f"2026-01-01T0{i}:00:00+00:00", "Temperature": 20+i, "Humidity": 80-i}
            for i in range(4)
        ]}
        trends = self.d.trends
        trends.range.setCurrentIndex(4)
        QTest.qWait(100)
        chart = trends.charts[0]
        probe = chart.probe
        self.assertEqual(len(probe.x), 4)
        self.assertEqual(chart.legend.labels, ("Cached API",))
        view = chart.graph.getViewBox()
        pos = view.mapViewToScene(QPointF(probe.x[2], 22))
        chart.graph.scene().sigMouseMoved.emit(pos)
        self.assertTrue(probe.isVisible())
        self.assertIn("09:00", probe.lines[0])
        self.assertIn("22.00 °C", probe.lines[1])
        view.scaleBy((0.8, 0.8))
        self.assertFalse(probe.isVisible())
        trends.range.setCurrentIndex(0)
        self.assertEqual(len(probe.x), 0)
        self.assertEqual(chart.legend.labels, ("No data",))

    def test_scene_change_offline_and_late_city_response(self):
        from datetime import datetime, timedelta
        from core.climate import CITIES
        from core.sky import VN
        c = self.ctrl.climate
        now = datetime.now(VN) - timedelta(seconds=2)
        rain = dict(current=dict(Timestamp=now.isoformat(), WeatherCode=61))
        signals = QSignalSpy(c.weatherUpdated)
        c.api_state = "Offline"
        c.weather = rain
        c.changed.emit()
        self.assertEqual(self.w.theme.effect, "rain")
        self.assertTrue(self.w.frames.isActive())
        self.ctrl.prefer("motion", False)
        self.assertFalse(self.w.frames.isActive())
        self.w.select_sky(now + timedelta(minutes=31))
        self.assertFalse(self.w.theme.effect)
        c.city = CITIES[1]
        c._clear()
        c._done("API update", dict(_coords=CITIES[0][1:], weather=rain), "")
        self.assertEqual(c.weather, {})
        self.assertFalse(self.w.theme.effect)
        self.assertEqual(len(signals), 0)
        self.assertFalse(self.log.recent())
        click(self.d.actions.on)
        self.assertTrue(all(device.enabled for device in self.m.devices.values()))

    def test_clock_ticks(self):
        spy = QSignalSpy(self.ctrl.tick)
        self.assertTrue(spy.wait(1700))
        self.assertEqual(self.mobile.header.now, self.desktop.header.now)

    def test_responsive_and_scroll(self):
        self.m.rename(3, "Ổ điện phòng thực hành số 1")
        self.m.set_device(3, True)
        for width, height in [
            (320, 480),
            (360, 640),
            (390, 844),
            (540, 740),
            (820, 800),
            (919, 700),
            (920, 620),
            (1024, 680),
            (1120, 768),
            (1280, 720),
            (1280, 800),
            (1366, 768),
            (1440, 900),
            (1920, 1080),
        ]:
            with self.subTest(width=width, height=height):
                self.w.resize(width, height)
                QTest.qWait(35)
                phone = width < self.w.BREAKPOINT
                self.assertEqual(self.w.phone, phone)
                shell = self.mobile if phone else self.desktop
                self.assertTrue(shell.isVisible())
                home = shell.pages.dashboard
                cards = list(home.grid.cards.values())
                self.assertTrue(home.grid.cards[3].toggle.isChecked())
                for a, b in combinations(cards, 2):
                    self.assertFalse(a.geometry().intersects(b.geometry()))
                    self.assertLessEqual(abs(a.width() - b.width()), 1)
                for card in cards:
                    self.assertTrue(card.rect().contains(card.toggle.geometry()))
                    self.assertTrue(card.rect().contains(card.edit.geometry()))
                scroll = shell.pages.widget(0)
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                if width in [320, 360, 390]:
                    self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
                    scroll.ensureWidgetVisible(home.actions.on)
                    self.app.processEvents()
                    self.assertFalse(home.actions.on.visibleRegion().isEmpty())
                elif width in [1280, 1366, 1440]:
                    self.assertEqual(scroll.verticalScrollBar().maximum(), 0)
