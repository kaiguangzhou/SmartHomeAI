"""End-to-end tests using the released data in disposable directories."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pandas as pd
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from core.climate import CITIES, ROOT
from core.controller import Controller
from main import Window, make_app
from services.logger import ActivityLog


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def wait(self, condition, timeout=60):
        end = time.monotonic() + timeout
        while not condition():
            self.assertLess(time.monotonic(), end, "Qt job timed out")
            QTest.qWait(20)
        self.app.processEvents()

    def finish(self):
        self.wait(lambda: not self.c.busy)
        self.assertFalse(self.c.failed, self.c.message)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.log = ActivityLog(self.path / "activity.sqlite3")
        self.log.put("minutes", "0")
        self.ctrl = Controller(self.log)
        self.c = self.ctrl.climate
        self.w = Window(self.ctrl)
        self.w.resize(1440, 900)
        self.w.show()
        self.wait(lambda: self.c.report or self.c.failed or self.c.model_error)
        self.finish()
        self.assertTrue(self.c.report, self.c.model_error)
        self.desktop = self.w.desktop.pages
        self.mobile = self.w.mobile.pages

    def tearDown(self):
        self.c.tasks.stop()
        self.wait(lambda: not self.c.busy)
        self.ctrl.timer.stop()
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(30)
        self.log.close()
        self.tmp.cleanup()

    def test_reproduce_scores_offline_predict_evaluate_export(self):
        self.assertEqual(len(self.c.frame), 17544)
        self.assertEqual(self.c.gaps, 0)
        self.assertEqual(self.c.source_label, "Historical data")
        self.assertIn("2026-01-01T00", self.c.prediction["target_time"])
        saved = self.c.report
        self.ctrl.navigate(3)
        self.desktop.ai.buttons["Predict Weather"].click()
        self.finish()
        self.desktop.ai.buttons["Evaluate Model"].click()
        self.finish()
        self.assertEqual(len(self.c.report["predictions"]), 2628)
        scores = self.c.report["metrics"]
        df = pd.DataFrame(self.c.report["predictions"])
        for key in ["Temperature", "Humidity"]:
            for prefix, tag in [("pred_", ""), ("baseline_", "baseline_")]:
                for name, metric in [
                    ("mae", mean_absolute_error),
                    ("rmse", root_mean_squared_error),
                ]:
                    self.assertAlmostEqual(
                        scores[key][tag + name], metric(df[key], df[prefix + key]), places=8
                    )
                    self.assertAlmostEqual(
                        scores[key][tag + name], saved["metrics"][key][tag + name], places=4
                    )
        dst = self.path / "export.zip"
        with patch("ui.climate_pages.QFileDialog.getSaveFileName", return_value=(str(dst), "ZIP")):
            self.desktop.ai.buttons["Export Results"].click()
            self.finish()
        with ZipFile(dst) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("model/location.json", z.namelist())
            self.assertEqual(json.loads(z.read("results.json"))["report"]["metrics"], scores)
        self.assertEqual(self.ctrl.manager.counts, (4, 0))

    def test_gui_training_stop_reload_and_device_controls(self):
        self.ctrl.navigate(3)
        ai = self.desktop.ai
        markers = []
        self.c.training.connect(lambda: markers.append(self.c.history[-1]["epoch"]))
        ai.buttons["Train Model"].click()
        self.wait(lambda: bool(markers) or not self.c.busy)
        self.assertTrue(self.c.busy)
        self.ctrl.navigate(0)
        QTest.mouseClick(self.desktop.dashboard.grid.cards[4].toggle, Qt.LeftButton)
        self.assertEqual(self.ctrl.manager.devices[4].status, "OPEN")
        self.assertTrue(self.mobile.dashboard.grid.cards[4].toggle.isChecked())
        self.ctrl.navigate(3)
        self.assertTrue(ai.buttons["Stop Training"].isEnabled())
        ai.buttons["Stop Training"].click()
        self.wait(lambda: not self.c.busy)
        self.assertEqual(self.c.message, "Stopped")
        self.assertEqual(self.c.folder, ROOT / "models" / "hcm")
        self.assertFalse(list((self.path / "models").iterdir()))
        ai.epochs.setValue(1)
        ai.buttons["Train Model"].click()
        self.finish()
        self.assertEqual(len(self.c.history), 1)
        self.assertTrue((self.c.folder / "model.npz").exists())
        self.assertTrue((self.c.folder / "location.json").exists())
        with patch(
            "ui.climate_pages.QFileDialog.getExistingDirectory",
            return_value=str(ROOT / "models" / "hcm"),
        ):
            ai.buttons["Load Model"].click()
            self.finish()
        self.assertEqual(len(self.c.history), 20)
        self.assertEqual(self.ctrl.manager.counts, (4, 1))

    def test_csv_ui_cache_failure_change_city(self):
        dst = self.path / "roundtrip.csv"
        self.ctrl.navigate(4)
        with patch("ui.climate_pages.QFileDialog.getSaveFileName", return_value=(str(dst), "CSV")):
            self.desktop.data.buttons["Export CSV"].click()
            self.finish()
        with patch("ui.climate_pages.QFileDialog.getOpenFileName", return_value=(str(dst), "CSV")):
            self.desktop.data.buttons["Import Dataset"].click()
            self.finish()
        self.assertEqual(self.c.last_stats["duplicates"], 17544)
        self.assertEqual(len(self.c.frame), 17544)
        before = self.c.prediction.copy()
        with (
            self.assertLogs(level="ERROR"),
            patch("services.weather_api.live", side_effect=RuntimeError("network unavailable")),
        ):
            self.desktop.dashboard.weather.open.click()
            self.wait(lambda: not self.c.busy)
        self.assertEqual(self.c.api_state, "Offline")
        self.assertEqual(self.c.prediction, before)
        self.ctrl.navigate(5)
        self.desktop.settings.weather.city.setCurrentIndex(1)
        self.desktop.settings.weather.apply.click()
        self.finish()
        self.assertEqual(self.c.city, CITIES[1])
        self.assertEqual(self.mobile.settings.weather.city.currentIndex(), 1)
        self.assertTrue(self.c.frame.empty)
        self.assertIsNone(self.c.report)
        self.assertIsNone(self.c.prediction)
        with self.assertLogs(level="ERROR"):
            self.c.ai("Load Model", ROOT / "models" / "hcm")
            self.wait(lambda: not self.c.busy)
        self.assertTrue(self.c.failed)
        self.assertIsNone(self.c.folder)

    def test_missing_model_during_inference(self):
        # Use a missing temporary path without touching the shipped bundle.
        self.assertIsNotNone(self.c.prediction)
        self.c.folder = self.path / "missing-model"
        with self.assertLogs(level="ERROR"):
            self.c.ai("Predict Weather")
            self.wait(lambda: not self.c.busy)
        self.assertTrue(self.c.failed)
        self.assertIsNone(self.c.prediction)
        self.assertTrue(self.c.model_error)
        for pages in (self.desktop, self.mobile):
            self.assertIn("Model not ready", pages.ai.model.text())

    def test_browse_full_sqlite_history(self):
        self.ctrl.navigate(4)
        for pages in (self.desktop, self.mobile):
            table = pages.data
            self.assertEqual(table.table.rowCount(), 100)
            self.assertTrue(table.next_page.isEnabled())
            self.assertFalse(table.previous.isEnabled())
            first = table.table.item(0, 0).text()
            table.next_page.click()
            self.assertNotEqual(table.table.item(0, 0).text(), first)
            table.previous.click()
            self.assertEqual(table.table.item(0, 0).text(), first)
            table.search.setText("2025-02-28")
            table.search.returnPressed.emit()
            self.assertEqual(table.table.rowCount(), 24)
            self.assertEqual(table.table.item(0, 0).text(), "28/02/25 23:00")
            table.search.setText("2025-02-29")
            table.search.returnPressed.emit()
            self.assertEqual(table.table.rowCount(), 0)
            table.search.setText("2024-02")
            table.search.returnPressed.emit()
            self.assertIn("696 records", table.page_info.text())
            table.move_page(6)
            self.assertEqual(table.table.rowCount(), 96)
            self.assertFalse(table.next_page.isEnabled())
            table.search.clear()
            table.period.setCurrentIndex(1)
            self.assertEqual(table.table.rowCount(), 24)
            self.assertEqual(len(self.c.frame), 17544)

    def test_gap_button_restores_actual_historical_rows(self):
        c = self.c
        old = c.frame
        partial = old.drop(index=range(30, 99)).reset_index(drop=True)
        c._done("Import CSV", dict(frame=partial), "")
        self.assertEqual(c.largest_gap(), ("2024-01-02", "2024-01-05"))
        self.assertEqual(c.gaps, 69)
        # Feed the exact shipped hours into the archive client without using network.
        with patch("services.weather_api.archive", return_value=old.iloc[24:120].copy()) as api:
            self.desktop.data.fill.click()
            self.finish()
        api.assert_called_once()
        self.assertEqual(c.gaps, 0)
        self.assertFalse(self.desktop.data.fill.isEnabled())

    def test_all_page_widths_charts_and_time_selection(self):
        for width, height in [(320, 480), (390, 844), (920, 720), (1440, 900)]:
            self.w.resize(width, height)
            QTest.qWait(50)
            pages = self.mobile if self.w.phone else self.desktop
            for i in (*range(6), 7, 8):
                self.ctrl.navigate(i)
                self.app.processEvents()
                self.assertEqual(pages.widget(i).horizontalScrollBar().maximum(), 0, (width, i))
        for pages in (self.mobile, self.desktop):
            trends = pages.dashboard.trends
            trends.range.setCurrentIndex(2)
            for chart in trends.charts:
                self.assertEqual(len(chart.graph.listDataItems()[0].xData), 168)
            if pages == self.mobile:
                trends.choice.setCurrentIndex(1)
            pages.ai.range.setCurrentIndex(3)
            for chart in pages.ai.charts:
                lines = chart.graph.listDataItems()
                self.assertEqual([len(item.xData) for item in lines], [2628, 2628])
            self.assertEqual(len(pages.ai.loss_plot.graph.listDataItems()), 2)
