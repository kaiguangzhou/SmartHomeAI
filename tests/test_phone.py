"""Loopback integration tests for the opt-in phone transport."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from core.controller import Controller
from main import Window, make_app
from phone import PairDialog
from services.logger import ActivityLog
from services.phone_link import PhoneLink


class PhoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.log = ActivityLog(":memory:")
        self.ctrl = Controller(self.log)
        self.link = PhoneLink(self.ctrl)
        self.link.start("127.0.0.1")
        self.pool = ThreadPoolExecutor(1)

    def tearDown(self):
        self.ctrl.timer.stop()
        self.link.stop()
        self.pool.shutdown()
        self.log.close()

    def request(self, data=None, key=None):
        endpoint = self.link.server

        def work():
            c = HTTPConnection("127.0.0.1", endpoint.server_port, timeout=3)
            if data is None:
                c.request("GET", "/")
            else:
                c.request(
                    "POST",
                    "/api",
                    json.dumps(data),
                    {
                        "Content-Type": "application/json",
                        "Origin": "http://" + endpoint.host_and_port,
                        "X-Session": key if key is not None else endpoint.key,
                    },
                )
            r = c.getresponse()
            status, body = r.status, r.read()
            c.close()
            return status, body

        promise = self.pool.submit(work)
        while not promise.done():
            QTest.qWait(10)
        status, body = promise.result()
        return status, json.loads(body) if data is not None and body else body

    def test_phone_controls_and_desktop_feedback(self):
        status, page = self.request()
        self.assertEqual(status, 200)
        self.assertIn(b"const paired=true;", page)
        self.assertIn(b"'OPEN':'CLOSED'", page)
        self.assertNotIn(self.link.server.key.encode(), page)
        m = self.ctrl.manager
        m.set_device(3, True)
        self.assertTrue(self.request({"action": "state"})[1]["devices"][2]["on"])
        status, result = self.request({"action": "set", "id": 2, "on": True})
        self.assertEqual(status, 200)
        self.assertTrue(m.devices[2].enabled)
        self.assertEqual(result["climate"]["label"], "No data")
        self.assertEqual(result["climate"]["forecast"], "LSTM unavailable")
        self.assertEqual(
            [v["name"] for v in result["devices"]],
            ["Smart Fan", "Air Conditioner", "Smart Light", "Smart Window"],
        )
        self.assertEqual(self.request({"action": "rename", "id": 2, "name": "Quạt bàn"})[0], 200)
        self.assertEqual(m.devices[2].name, "Quạt bàn")
        self.ctrl.automation.select(2)
        self.request({"action": "all", "on": True})
        self.assertEqual(self.ctrl.automation.mode, 0)
        self.assertEqual(m.counts, (4, 4))
        status, result = self.request({"action": "all", "on": False})
        self.assertEqual(m.counts, (4, 0))
        self.assertEqual(len(result["log"]), 8)

    def test_session_and_validation(self):
        self.assertEqual(self.request({"action": "set", "id": 5, "on": True})[0], 422)
        self.assertEqual(self.request({"action": "set", "id": 3, "on": "OFF"})[0], 422)
        self.assertEqual(self.request({"action": "state"}, key="")[0], 403)
        old = self.link.server.key
        self.link.start("127.0.0.1")
        self.assertEqual(self.request({"action": "state"}, key=old)[0], 403)
        self.assertEqual(self.ctrl.manager.counts, (4, 0))

    def test_qr_dialog(self):
        w = Window(self.ctrl)
        with patch("phone.interfaces", return_value=[("Loopback", "127.0.0.1")]):
            pair = PairDialog(self.ctrl, w)
        try:
            pair.show()
            QTest.qWait(80)
            self.assertFalse(pair.qr.pixmap().isNull())
            self.assertIn("/#", pair.url.text())
            pair.button.click()
            self.assertIsNone(pair.link.server)
            pair.button.click()
            self.assertIsNotNone(pair.link.server)
        finally:
            pair.link.stop()
            pair.close()
            w.close()
