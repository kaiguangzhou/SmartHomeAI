"""Khách HTTP của Open-Meteo. Mọi truy vấn đều dùng UTC và đơn vị hệ mét."""

import pandas as pd
import requests

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
FIELDS = {
    "time": ("Timestamp", "iso8601"),
    "temperature_2m": ("Temperature", "°C"),
    "relative_humidity_2m": ("Humidity", "%"),
    "pressure_msl": ("Pressure", "hPa"),
    "wind_speed_10m": ("WindSpeed", "km/h"),
    "rain": ("Rain", "mm"),
    "cloud_cover": ("CloudCover", "%"),
    "precipitation_probability": ("RainProbability", "%"),
    "weather_code": ("WeatherCode", "wmo code"),
    "showers": ("Showers", "mm"),
}
ARCHIVE_FIELDS = "temperature_2m,relative_humidity_2m,pressure_msl,wind_speed_10m,rain,cloud_cover"
LIVE_FIELDS = ARCHIVE_FIELDS + ",precipitation_probability,weather_code,showers"


def _get(url, coords, **query):
    lat, lon = coords
    params = {
        "latitude": lat,
        "longitude": lon,
        "timezone": "UTC",
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
        **query,
    }
    try:
        response = requests.get(url, params=params, timeout=(15, 30 if url == ARCHIVE else 15))
        if response.status_code == 429:
            raise RuntimeError("Open-Meteo đã giới hạn số lượt truy vấn. Vui lòng thử lại sau.")
        response.raise_for_status()
    except requests.Timeout as exc:
        raise RuntimeError("Quá thời gian chờ phản hồi từ Open-Meteo.") from exc
    except requests.HTTPError as exc:
        raise RuntimeError(f"Open-Meteo trả về lỗi HTTP {response.status_code}.") from exc
    except requests.RequestException as exc:
        raise RuntimeError("Không thể kết nối Open-Meteo. Vui lòng kiểm tra mạng.") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise ValueError("Open-Meteo trả về dữ liệu không đúng định dạng JSON.") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("Open-Meteo không trả về dữ liệu thời tiết hợp lệ.")
    if payload.get("utc_offset_seconds") != 0:
        raise ValueError("Múi giờ phản hồi của Open-Meteo không phải UTC.")
    return payload


def _frame(payload, section):
    data, units = payload.get(section), payload.get(section + "_units")
    if not isinstance(data, dict) or not isinstance(units, dict):
        raise ValueError(f"Phản hồi Open-Meteo thiếu dữ liệu hoặc đơn vị cho {section}.")
    if not {"time", "temperature_2m", "relative_humidity_2m"}.issubset(data):
        raise ValueError(f"Open-Meteo thiếu mốc giờ, nhiệt độ hoặc độ ẩm trong {section}.")
    columns = {}
    for field, (name, expected) in FIELDS.items():
        if field not in data:
            continue
        if units.get(field) != expected:
            raise ValueError(f"Đơn vị Open-Meteo của {field} không khớp {expected}.")
        value = data[field]
        if section == "current":
            value = [value]
        if not isinstance(value, list):
            raise ValueError(f"Trường {field} của Open-Meteo phải là một danh sách.")
        columns[name] = value
    try:
        frame = pd.DataFrame(columns)
    except ValueError as exc:
        raise ValueError("Các chuỗi thời tiết Open-Meteo có số giờ khác nhau.") from exc
    # Forecast tách riêng mưa rào. Archive đã tính thành phần này trong rain.
    if "Showers" in frame and "Rain" in frame:
        rain = pd.to_numeric(frame["Rain"], errors="coerce")
        showers = pd.to_numeric(frame.pop("Showers"), errors="coerce")
        frame["Rain"] = (rain + showers).round(3)
    return frame


def archive(coords, start, end):
    payload = _get(ARCHIVE, coords, start_date=start, end_date=end, hourly=ARCHIVE_FIELDS)
    return _frame(payload, "hourly")


def live(coords):
    payload = _get(
        FORECAST, coords, current=LIVE_FIELDS + ",is_day", daily="sunrise,sunset", hourly=LIVE_FIELDS, past_hours=96, forecast_hours=49
    )
    current = _frame(payload, "current")
    daily = payload.get("daily")
    if not isinstance(daily, dict):
        daily = {}
    day = payload["current"].get("is_day")
    current.attrs["sky"] = {
        "is_day": day if day in (0, 1) else None,
        "sunrise": daily.get("sunrise", []),
        "sunset": daily.get("sunset", []),
    }
    return current, _frame(payload, "hourly")
