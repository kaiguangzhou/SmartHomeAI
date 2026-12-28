"""No GUI, real device, internet connection or persistent user data required."""

import tempfile
import unittest
from pathlib import Path

from core.device_manager import DeviceManager
from services.communication import Simulation, command_for
from services.logger import ActivityLog


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.log = ActivityLog(":memory:")
        self.addCleanup(self.log.close)
        self.m = DeviceManager(self.log, Simulation())

    def test_fresh_start(self):
        self.assertEqual(self.m.counts, (4, 0))
        self.assertFalse(self.log.recent())
        self.assertIsNone(self.m.transport.last_command)

    def test_commands(self):
        for i in range(1, 5):
            self.m.set_device(i, True)
            self.assertEqual(self.m.transport.last_command, f"DEV{i}_ON")
            self.m.set_device(i, False)
            self.assertEqual(self.m.transport.last_command, f"DEV{i}_OFF")
        self.assertEqual(command_for(None, True), "ALL_ON")
        self.assertEqual(command_for(None, False), "ALL_OFF")

    def test_batch_is_consistent(self):
        self.m.set_device(3, True)
        snapshots = []
        self.m.changed.connect(lambda d: snapshots.append(self.m.counts))
        self.m.set_all(True)
        self.assertEqual(snapshots, [(4, 4)] * 3)
        self.assertEqual(self.m.transport.last_command, "ALL_ON")
        self.m.set_all(True)
        self.assertEqual(len(self.log.recent()), 4)
        self.m.set_all(False)
        self.assertEqual(self.m.transport.last_command, "ALL_OFF")
        self.assertEqual(self.m.counts, (4, 0))
        self.assertEqual(len(self.log.recent()), 8)

    def test_rename_validation_and_snapshot(self):
        for bad in ["   ", " smart light ", "x" * 33]:
            with self.assertRaises(ValueError):
                self.m.rename(1, bad)
        self.m.set_device(1, True)
        self.m.rename(1, "  Đèn   bàn  ")
        self.assertEqual(self.log.recent()[0].name, "Smart Fan")
        self.assertEqual(self.m.devices[1].name, "Đèn bàn")
        self.assertTrue(self.m.devices[1].enabled)

    def test_reopen_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log.sqlite3"
            first = ActivityLog(path)
            m = DeviceManager(first, Simulation())
            m.rename(4, "Cửa sổ")
            m.set_device(4, True)
            first.close()
            second = ActivityLog(path)
            try:
                m = DeviceManager(second, Simulation())
                self.assertEqual(m.devices[4].name, "Cửa sổ")
                self.assertEqual(m.counts, (4, 0))
                self.assertEqual(len(second.recent()), 1)
                self.assertTrue(second.recent()[0].enabled)
            finally:
                second.close()

    def test_transport_failure(self):
        class Unavailable:
            def send(self, command):
                raise OSError("Unavailable")

        self.m.transport = Unavailable()
        messages = []
        self.m.error.connect(messages.append)
        self.m.set_all(True)
        self.assertEqual(self.m.counts, (4, 0))
        self.assertEqual(messages, ["Unavailable"])
        self.assertFalse(self.log.recent())
