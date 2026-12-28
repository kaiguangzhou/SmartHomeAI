"""Chuẩn hoá giờ UTC và kiểm tra chất lượng trước khi lưu hay dự báo."""

from math import inf

import pandas as pd

COLUMNS = ["Timestamp", "Temperature", "Humidity", "Pressure", "WindSpeed", "Rain", "CloudCover"]
REQUIRED = COLUMNS[:3]
LIVE_COLUMNS = COLUMNS + ["RainProbability", "WeatherCode"]
# Giới hạn kiểm tra khi nhập dữ liệu thời tiết gần mặt đất.
RANGES = {
    "Temperature": (-100, 80),
    "Humidity": (0, 100),
    "Pressure": (1, 1300),
    "WindSpeed": (0, inf),
    "Rain": (0, inf),
    "CloudCover": (0, 100),
    "RainProbability": (0, 100),
    "WeatherCode": (0, 99),
}


def location(lat, lon):
    lat, lon = float(lat), float(lon)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Vĩ độ phải nằm trong [-90, 90] và kinh độ trong [-180, 180].")
    return lat, lon


def normalize(raw, *, live=False):
    """Dữ liệu thiếu/có giá trị bất hợp lệ giữ là NaN, không nội suy."""
    missing = set(REQUIRED).difference(raw.columns)
    if missing:
        raise ValueError("Thiếu cột bắt buộc " + ", ".join(sorted(missing)))
    columns = LIVE_COLUMNS if live else COLUMNS
    frame = raw.reindex(columns=columns).copy()
    stamps = frame["Timestamp"]
    if not pd.api.types.is_datetime64_any_dtype(stamps):
        # Không tự gán 00:00 cho ngày thiếu thông tin giờ.
        stamps = stamps.astype("string").str.strip()
        stamps = stamps.where(stamps.str.match(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}"))
    frame["Timestamp"] = pd.to_datetime(stamps, format="ISO8601", utc=True, errors="coerce").astype(
        "datetime64[ns, UTC]"
    )
    for name in columns[1:]:
        values = pd.to_numeric(frame[name], errors="coerce").astype("float64")
        if name == "WeatherCode":
            values = values.where(values == values.round())
        frame[name] = values.where(values.between(*RANGES[name]) & (values != inf))
    return frame


def history(frame, now, *, first=None, last=None):
    """Lọc giờ đã qua. Đếm riêng giờ trùng và giờ thiếu/dòng lỗi."""
    if first is not None:
        # Archive trả cả ngày cuối. Bỏ qua các giờ hôm nay chưa tới.
        frame = frame[frame.Timestamp.isna() | frame.Timestamp.between(first, last)]
    ts = frame["Timestamp"]
    eligible = (ts == ts.dt.floor("h")) & (ts <= now)
    valid_times = ts[eligible]
    if first is None and not valid_times.empty:
        first, last = valid_times.min(), valid_times.max()
    # Các dòng trống nhiệt độ/độ ẩm đã bị loại chỉ được tính một lần.
    valid = frame.loc[eligible, COLUMNS].dropna(subset=REQUIRED)
    missing = len(frame) - len(valid)
    if first is not None:
        hours = int((last - first) / pd.Timedelta(hours=1)) + 1
        missing += hours - valid_times.nunique()
    result = valid.drop_duplicates("Timestamp").sort_values("Timestamp", ignore_index=True)
    duplicates = len(valid) - len(result)
    return result, duplicates, missing


def as_record(row):
    """Giá trị JSON dùng None thay cho NaN và giữ múi giờ của mốc UTC."""
    record = {}
    for key in LIVE_COLUMNS:
        value = row[key]
        if pd.isna(value):
            value = None
        elif key == "Timestamp":
            value = value.isoformat()
        elif key == "WeatherCode":
            value = int(value)
        else:
            value = float(value)
        record[key] = value
    return record
