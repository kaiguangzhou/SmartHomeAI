from datetime import datetime, timedelta, timezone

from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Every supported location in CITIES uses Vietnam civil time.
try:
    VN = ZoneInfo("Asia/Ho_Chi_Minh")
except ZoneInfoNotFoundError:  # Windows without an IANA time zone database
    VN = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")


class Scene(NamedTuple):
    phase: str
    effect: str = ""
    strength: int = 0


def local_time(value):
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)).astimezone(VN)
    except (ValueError, AttributeError, TypeError, OverflowError):
        return None


def sun_today(sky, now):
    sun = {}
    for key in ("sunrise", "sunset"):
        values = sky.get(key)
        if isinstance(values, (list, tuple)):
            for value in values:
                local = local_time(value)
                if local and local.date() == now.date():
                    sun[key] = local
                    break
    return sun


def phase_at(now, sky, fresh):
    sun = sun_today(sky, now)
    if len(sun) == 2 and sun["sunrise"] < sun["sunset"]:
        rise, setting = sun["sunrise"], sun["sunset"]
        if rise.hour < 12 and rise - timedelta(minutes=30) <= now < rise + timedelta(minutes=45):
            return "dawn"
        if setting - timedelta(minutes=45) <= now < setting + timedelta(minutes=30):
            return "sunset"
        return "day" if rise <= now < setting else "night"
    if fresh and sky.get("is_day") in (0, 1):
        return "day" if sky["is_day"] else "night"
    minutes = now.hour * 60 + now.minute
    if 330 <= minutes < 390:
        return "dawn"
    if 390 <= minutes < 1020:
        return "day"
    return "sunset" if 1020 <= minutes < 1110 else "night"


def fresh_observation(snapshot, now):
    """Both measurement and download must be within the cache lifetime."""
    row = snapshot.get("current") or {}
    observed = local_time(row.get("Timestamp"))
    updated = local_time(snapshot.get("updated")) if "updated" in snapshot else observed
    return all(t and timedelta(0) <= now - t <= timedelta(minutes=30)
                for t in (observed, updated))


def scene_for(snapshot, now, override="Auto"):
    """The caller supplies the selected city's snapshot. Ignore all forecast rows."""
    now = now.astimezone(VN)
    row = snapshot.get("current") or {}
    fresh = fresh_observation(snapshot, now)
    phase = phase_at(now, snapshot.get("sky") or {}, fresh)
    if override in ("Dark", "Light"):
        phase = "night" if override == "Dark" else "day"
    code = row.get("WeatherCode") if fresh else None
    if code in (2, 3):
        clouds = row.get("CloudCover")
        cover = clouds if clouds is not None else (55 if code == 2 else 95)
        return Scene(phase, "cloud", min(4, max(1, round(cover / 25))))
    if code in (45, 48):
        return Scene(phase, "fog", 1 if code == 45 else 2)
    if code in (71, 73, 75, 77, 85, 86):
        return Scene(phase, "snow", 3 if code in (75, 86) else 2)
    if code in (51, 53, 55, 56, 57):
        return Scene(phase, "drizzle", 1 if code in (51, 56) else 2)
    if code in (95, 96, 97, 99):
        return Scene(phase, "storm", 3 if code == 95 else 4)
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        # Open-Meteo service combines showers with measured rain in millimetres.
        amount = (row.get("Rain") or 0) + (row.get("Showers") or 0)
        level = 3 if code in (65, 67, 82) else 2 if code in (63, 81) else 1
        return Scene(phase, "rain", max(level, 3 if amount >= 2 else 2 if amount >= .5 else 1))
    return Scene(phase)



def group(code):
    if code in (95, 96, 97, 99):
        return "storm"
    if code in range(51, 68) or code in range(80, 83):
        return "rain"
    if code in (3, 45, 48, 85, 86) or code in range(71, 78):
        return "cloudy"
    return "clear" if code in (0, 1, 2) else "unknown"


def resolve(code, sky, now=None, override="Auto"):
    now = now or datetime.now(VN)
    sun = sun_today(sky, now)
    day = sky.get("is_day")
    if len(sun) == 2:
        day = sun["sunrise"] <= now < sun["sunset"]
    if day not in (0, 1):
        day = 6 <= now.hour < 18
    kind = group(code)
    if override != "Auto":
        day = override == "Light"
    elif kind == "clear":
        for key, instant in sun.items():
            if abs((now - instant).total_seconds()) <= 1800:
                return key
    if kind == "clear" and day:
        return "sunny_day"
    if kind == "unknown":
        kind = "cloudy"
    return kind + ("_day" if day else "_night")
