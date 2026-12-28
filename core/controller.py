"""Application state shared by both shells. All data signals live here or on manager."""

import sqlite3
from datetime import datetime

from PyQt5.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot

from core.automation import Automation
from core.climate import Climate
from core.sky import VN
from core.pixel_room import RoomPreferences
from core.device_manager import DeviceManager
from services.communication import Simulation


class Controller(QObject):
    pageChanged = pyqtSignal(int)
    tick = pyqtSignal(object)
    preferencesChanged = pyqtSignal()
    requestMode = pyqtSignal(bool)  # True = phone
    requestRename = pyqtSignal(int)

    def __init__(self, log, transport=None):
        super().__init__()
        self.log = log
        self.manager = DeviceManager(log, transport or Simulation())
        self.room = RoomPreferences(self)
        self.page = 0
        self.climate = Climate(log)
        self.automation = Automation(self)
        self.theme = log.get("theme", "Auto")
        if self.theme not in ("Auto", "Light", "Dark"):
            self.theme = "Auto"
        self.motion = log.get("motion", "1") == "1"
        self.clock24 = log.get("clock24", "1") == "1"
        from core.scenes import Scenes
        from core.assistant import Assistant
        self.notifications = log.get("notifications","1")=="1"
        self.scenes = Scenes(self)
        self.assistant = Assistant(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_time)
        self.timer.start(1000)

    @pyqtSlot()
    def update_time(self):
        self.tick.emit(datetime.now(VN))

    @pyqtSlot(int)
    def navigate(self, index):
        if 0 <= index < 12 and index != self.page:
            self.page = index
            self.pageChanged.emit(index)
            self.update_time()

    def prefer(self, key, value):
        if key not in ("motion", "clock24","notifications"):
            raise KeyError(key)
        try:
            self.log.put(key, str(int(value)))
            setattr(self, key, value)
        except sqlite3.Error as exc:
            self.manager.error.emit(str(exc))
            return False
        self.preferencesChanged.emit()
        self.update_time()
        return True

    def time_text(self, stamp, seconds=True):
        pattern = "%H:%M" if self.clock24 else "%I:%M"
        if seconds:
            pattern += ":%S"
        if not self.clock24:
            pattern += " %p"
        return stamp.strftime(pattern)
