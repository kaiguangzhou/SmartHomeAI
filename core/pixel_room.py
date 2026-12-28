"""Local Pixel Room preferences, scene selection and simulation commands."""
import re
from datetime import timedelta
from math import acos, cos, degrees, pi, radians, sin, tan
import sqlite3
import unicodedata

from PyQt5.QtCore import QObject, pyqtSignal

from core.sky import VN, fresh_observation, scene_for, sun_today

ROOMS = ("day", "sunny", "rain", "night", "fog", "sunrise", "sunset", "rain_night")
OPTIONS = {"scene": ("auto", *ROOMS), "animation": ("on", "off"),
           "quality": ("medium", "low", "high"), "language": ("vi", "en")}


def solar_fallback(now, coords):
    """Estimate civil sunrise/set for Vietnamese cities when the daily API is absent."""
    latitude, longitude = coords
    angle = 2*pi*(now.timetuple().tm_yday-1)/365
    equation = 229.18*(.000075 + .001868*cos(angle) - .032077*sin(angle)
                       - .014615*cos(2*angle) - .040849*sin(2*angle))
    declination = radians(23.44)*sin(2*pi*(now.timetuple().tm_yday-81)/365)
    lat = radians(latitude)
    cosine = cos(radians(90.833))/(cos(lat)*cos(declination))-tan(lat)*tan(declination)
    span = 4*degrees(acos(max(-1.,min(1.,cosine))))
    noon = now.replace(hour=0,minute=0,second=0,microsecond=0) + timedelta(
        minutes=720-4*longitude-equation+now.utcoffset().total_seconds()/60)
    return {key:[(noon+timedelta(minutes=offset)).isoformat()]
            for key,offset in (("sunrise",-span),("sunset",span))}


def choose_room(snapshot, now, coords=None):
    now = now.astimezone(VN)
    sky = snapshot.get("sky") or {}
    solar = sun_today(sky,now)
    if coords and (len(solar)!=2 or solar["sunrise"].hour>=12 or solar["sunrise"]>=solar["sunset"]):
        if not fresh_observation(snapshot,now) or sky.get("is_day") not in (0,1):
            sky = {**sky,**solar_fallback(now,coords)}
        else:
            sky = {"is_day":sky["is_day"]}
        snapshot = {**snapshot,"sky":sky}
    phase, effect, _ = scene_for(snapshot, now)
    row = snapshot.get("current") or {}
    if fresh_observation(snapshot, now):
        if effect in ("drizzle", "rain", "storm"):
            sun = sun_today(snapshot.get("sky") or {}, now)
            daylight = (sun["sunrise"] <= now < sun["sunset"] if len(sun) == 2
                        else phase != "night")
            return "rain" if daylight else "rain_night"
        cover = row.get("CloudCover") or 0
        if phase != "night" and (effect == "fog" or row.get("WeatherCode") == 3 or cover >= 90):
            return "fog"
        if phase == "day" and row.get("WeatherCode") in (0, 1) and cover < 35:
            return "sunny"
    return "sunrise" if phase == "dawn" else phase


def normalize(text):
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


class RoomPreferences(QObject):
    changed = pyqtSignal()

    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.ctrl = ctrl
        saved_mode = ctrl.log.get("room_mode", "")
        legacy_scene = ctrl.log.get("room_scene", "auto")
        self.mode = saved_mode if saved_mode in ("auto", "custom") else (
            "custom" if legacy_scene != "auto" else "auto")
        saved_custom = ctrl.log.get("room_custom_scene", "")
        self.custom_scene = saved_custom if saved_custom in ROOMS else (
            legacy_scene if legacy_scene in ROOMS else "day")
        for key, choices in OPTIONS.items():
            value = ctrl.log.get("room_" + key, choices[0])
            setattr(self, key, value if value in choices else choices[0])
        if saved_mode == "auto":
            self.scene = "auto"
        elif saved_mode == "custom":
            if saved_custom not in ROOMS and self.scene != "auto":
                self.custom_scene = self.scene
        elif self.scene != "auto":
            self.mode, self.custom_scene = "custom", self.scene

    def save(self, key, value):
        if key in ("mode", "custom_scene"):
            choices = ("auto", "custom") if key == "mode" else ROOMS
            if value not in choices:
                raise ValueError(value)
            try:
                self.ctrl.log.put("room_" + key, value)
            except sqlite3.Error as exc:
                self.ctrl.manager.error.emit(str(exc))
                return False
            setattr(self, key, value)
            self.changed.emit()
            return True
        if value not in OPTIONS[key]:
            raise ValueError(value)
        settings = {"room_" + key: value}
        mode = self.mode
        custom_scene = self.custom_scene
        if key == "scene":
            mode = "auto" if value == "auto" else "custom"
            if value != "auto":
                custom_scene = value
                settings["room_mode"] = mode
                settings["room_custom_scene"] = custom_scene
            else:
                settings["room_mode"] = mode
        try:
            self.ctrl.log.put_many(settings)
            setattr(self, key, value)
            self.mode, self.custom_scene = mode, custom_scene
        except sqlite3.Error as exc:
            self.ctrl.manager.error.emit(str(exc))
            return False
        self.changed.emit()
        return True

    def select_auto(self):
        return self.save("scene", "auto")

    def select_custom(self, scene=None):
        return self.save("scene", scene) if scene is not None else self.save("mode", "custom")

    def tr_text(self, en, vi):
        return vi if self.language == "vi" else en

    def command(self, text, validate=False):
        """Only accept one explicit instruction. Use the existing manual override path."""
        words = normalize(text).strip("!.?")
        words = re.sub(r"^(?:hay |lam on |giup toi |can you |could you )", "", words)
        words = re.sub(r" (?:giup toi|giup minh|please|nhe)$", "", words)
        match = re.fullmatch(r"(?:please )?(?:turn |switch )?(on|off|open|close|bat|tat|mo|dong) (?:the )?(.+)", words)
        if match:
            action, name = match.groups()
        else:
            match = re.fullmatch(r"(?:please )?(?:turn |switch )?(?:the )?(.+) (on|off)", words)
            if not match:
                return False
            name, action = match.groups()
        manager = self.ctrl.manager
        aliases = (("fan", "quat"), ("ac", "air conditioner", "may lanh", "dieu hoa", "dh", "ml"),
                   ("lamp", "light", "den", "den ban"), ("window", "cua so"))
        ids = [i for i, names in enumerate(aliases, 1)
               if name in (*names, normalize(manager.devices[i].name))]
        if len(ids) != 1 or (action in ("open", "close", "dong") and ids[0] != 4):
            return False
        enabled = action in ("bat", "mo", "on", "open")
        if validate:
            return True
        manager.set_device(ids[0], enabled)
        return manager.devices[ids[0]].enabled == enabled
