"""Domain state. Views observe this single instance and never mutate a device."""

import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime

from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from services.communication import command_for
from services.logger import Event


@dataclass(frozen=True)
class Device:
    id: int
    name: str
    icon: str
    enabled: bool = False

    @property
    def status(self):
        if self.icon == "window":
            return "OPEN" if self.enabled else "CLOSED"
        return "ON" if self.enabled else "OFF"

    @property
    def code(self):
        return f"Device {self.id:02d}"


DEFAULTS = (
    Device(1, "Smart Fan", "fan"),
    Device(2, "Air Conditioner", "ac"),
    Device(3, "Smart Light", "light"),
    Device(4, "Smart Window", "window"),
)


class DeviceManager(QObject):
    changed = pyqtSignal(object)  # Device
    countsChanged = pyqtSignal(int, int)  # total, active
    manual = pyqtSignal(object)
    activity = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, log, transport, defaults=DEFAULTS):
        super().__init__()
        self.log = log
        self.transport = transport
        self.devices = {
            d.id: replace(d, name=log.get(f"name.{d.id}", d.name), enabled=False) for d in defaults
        }

    @property
    def counts(self):
        return len(self.devices), sum(d.enabled for d in self.devices.values())

    @pyqtSlot(int, str)
    def rename(self, device_id, name):
        name = " ".join(name.split())
        if not 1 <= len(name) <= 32:
            raise ValueError("Enter a name with 1 to 32 characters.")
        if any(
            d.id != device_id and d.name.casefold() == name.casefold()
            for d in self.devices.values()
        ):
            raise ValueError("A device already has this name.")
        updated = replace(self.devices[device_id], name=name)
        self.log.put(f"name.{device_id}", name)
        self.devices[device_id] = updated
        self.changed.emit(updated)

    @pyqtSlot(int, bool)
    def set_device(self, device_id, enabled):
        self._apply(device_id, enabled)

    @pyqtSlot(bool)
    def set_all(self, enabled):
        self._apply(None, enabled)

    def _apply(self, device_id, enabled, source="Manual", reason=""):
        targets = self.devices.values() if device_id is None else (self.devices[device_id],)
        changes = [replace(d, enabled=enabled) for d in targets if d.enabled != enabled]
        if not changes:
            if source == "Manual":
                self.manual.emit(device_id)
            return True
        stamp = datetime.now().astimezone()
        try:
            self.transport.send(command_for(device_id, enabled))
            self.log.record([Event(stamp, d.id, d.name, enabled, source, reason) for d in changes])
        except (OSError, sqlite3.Error) as exc:
            for d in changes:
                self.changed.emit(self.devices[d.id])  # restore any clicked switches
            self.error.emit(str(exc))
            return
        if source == "Manual":
            self.manual.emit(device_id)
        self.devices.update({d.id: d for d in changes})
        for d in changes:
            self.changed.emit(d)
        self.countsChanged.emit(*self.counts)
        self.activity.emit()
        return True
