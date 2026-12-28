"""Outdoor simulation. Only fresh observations may trigger rules."""
from datetime import datetime, timezone, timedelta
from math import isfinite

from PyQt5.QtCore import QObject, pyqtSignal
from core.climate import is_current
from core.sky import group


def decisions(c, devices, fan, ac, night, now=None):
    now = now or datetime.now(timezone.utc)
    row = c.weather.get("current") or {}
    if c.api_state != "Online" or not is_current(row, now):
        return []
    plan = []
    if group(row.get("WeatherCode")) in ("rain", "storm"):
        plan.append((4, False, "Open-Meteo rain or storm"))
    if night and c.weather.get("sky", {}).get("is_day") == 0:
        plan.append((3, True, "Open-Meteo night"))
    p = c.prediction or {}
    try:
        start = datetime.fromisoformat(p["input_time"])
        end = datetime.fromisoformat(p["target_time"])
        t = float(p["Temperature"])
        if (c.folder is None or c.model_error or not isfinite(t)
                or end - start != timedelta(hours=1) or not start <= now < end):
            return plan
    except (ValueError, KeyError, TypeError):
        return plan
    # One degree release band. Switch off the other appliance first.
    cool = t >= ac - int(devices[2].enabled)
    blow = not cool and t >= fan - int(devices[1].enabled or devices[2].enabled)
    reason = f"LSTM +1h {t:.1f} °C"
    plan.extend(sorted([(1, blow, reason), (2, cool, reason)], key=lambda x: x[1]))
    return plan


class Automation(QObject):
    changed = pyqtSignal()
    modes = ("Manual Control", "AI Recommendation", "Auto Control")

    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.manager, self.c = ctrl.manager, ctrl.climate
        self.mode = 0
        try:
            fan = int(ctrl.log.get("fan_limit", "28"))
            ac = int(ctrl.log.get("ac_limit", "32"))
            if not 10 <= fan < ac <= 50:
                raise ValueError
        except (TypeError, ValueError):
            fan, ac = 28, 32
        self.rules = (fan, ac, ctrl.log.get("night_light", "0") == "1")
        self.manager.manual.connect(self.override)
        self.manager.activity.connect(self.changed)
        self.rain_rule = False
        self.c.weatherUpdated.connect(self.check_rain)
        self.c.weatherUpdated.connect(self.evaluate)
        self.c.changed.connect(self.changed)
        self.c.status.connect(self.changed)
        self.city = self.c.city
        self.c.locationChanged.connect(self.location_changed)

    def check_rain(self):
        if self.rain_rule:
            for i,state,reason in self.pending():
                if i == 4 and not state:
                    self.manager._apply(i,False,"Auto",reason)

    def location_changed(self):
        if self.city != self.c.city:
            self.city = self.c.city
            self.rain_rule = False
            self.select(0)

    def select(self, mode):
        self.mode = mode
        self.changed.emit()

    def override(self, device_id):
        if self.mode == 2:
            self.select(0)

    def pending(self):
        devices = self.manager.devices
        return [(i, state, reason) for i, state, reason in decisions(self.c, devices, *self.rules)
                if devices[i].enabled != state]

    def evaluate(self):
        if self.mode == 2:
            self.apply()
        self.changed.emit()

    def apply(self):
        if not self.mode:
            return
        for i, state, reason in self.pending():
            if not self.manager._apply(i, state, "Auto" if self.mode == 2 else "Suggested", reason):
                self.select(0)
                break
