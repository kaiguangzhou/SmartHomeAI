"""Đầu vào đồng bộ cho giao diện. Chỉ các giờ đã qua được dùng để huấn luyện."""

import math
import warnings
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from database import weather_store
from services import data_processor as dp
from services import weather_api

ARCHIVE_SOURCE = "Open-Meteo Archive"
CHUNK_DAYS = 90


def _now():
    return pd.Timestamp.now(tz="UTC")


def init_db(db):
    with weather_store.connection(db):
        pass


def read_frame(db, lat, lon):
    frame = dp.normalize(weather_store.load(db, dp.location(lat, lon)))
    return frame[frame.Timestamp <= _now()].reset_index(drop=True)


def _store(db, coords, raw, source, now, *, first=None, last=None, cancel=None):
    frame, duplicates, missing = dp.history(dp.normalize(raw), now, first=first, last=last)
    if frame.empty:
        raise ValueError(f"Không có giờ hợp lệ để lưu. Số giờ thiếu hoặc dòng lỗi: {missing}.")
    rows = weather_store.save(db, coords, frame, source, cancel=cancel)
    return {
        "rows": rows,
        "duplicates": duplicates + len(frame) - rows,
        "missing": missing,
        "source": source,
    }


def import_csv(db, lat, lon, path):
    coords = dp.location(lat, lon)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", pd.errors.ParserWarning)
            raw = pd.read_csv(path, encoding="utf-8-sig", dtype=str, index_col=False)
    except (
        UnicodeError,
        pd.errors.ParserError,
        pd.errors.ParserWarning,
        pd.errors.EmptyDataError,
    ) as exc:
        raise ValueError("Cần tệp CSV UTF-8 có dòng tiêu đề và dấu phẩy phân cột.") from exc
    return _store(db, coords, raw, "CSV", _now())


def export_csv(db, lat, lon, path):
    path = Path(path)
    if path.resolve() == Path(db).resolve():
        raise ValueError("Không thể ghi đè tệp cơ sở dữ liệu bằng CSV.")
    frame = read_frame(db, lat, lon)
    frame["Timestamp"] = frame["Timestamp"].map(lambda stamp: stamp.isoformat())
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="", delete=False)
    try:
        with temp:
            frame.to_csv(temp, index=False)
        Path(temp.name).replace(path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return len(frame)


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Đã huỷ thu thập, giữ nguyên dữ liệu.")


def collect(db, lat, lon, start, end, progress=None, cancel=None):
    """Tải từng đợt theo ngày UTC, chỉ ghi khi đã nhận đủ các phản hồi."""
    coords = dp.location(lat, lon)
    now = _now()
    try:
        dates = date.fromisoformat(start), date.fromisoformat(end)
        if (start, end) != tuple(day.isoformat() for day in dates):
            raise ValueError
        start, end = dates
    except (ValueError, TypeError) as exc:
        raise ValueError("Ngày cần theo định dạng YYYY-MM-DD.") from exc
    if not date(1940, 1, 1) <= start <= end <= now.date():
        raise ValueError("Chọn ngày từ 01/01/1940 đến hôm nay (UTC), ngày đầu ≤ ngày cuối.")
    cursor = start
    parts = []
    while cursor <= end:
        _check_cancel(cancel)
        until = min(end, cursor + timedelta(days=CHUNK_DAYS - 1))
        if progress:
            percent = 95 * (cursor - start).days // ((end - start).days + 1)
            progress(percent, f"Đang tải {cursor:%d/%m/%Y} – {until:%d/%m/%Y} UTC")
        part = weather_api.archive(coords, cursor.isoformat(), until.isoformat())
        parts.append(part)
        cursor = until + timedelta(days=1)
    _check_cancel(cancel)
    if progress:
        progress(95, "Đang kiểm tra và ghi dữ liệu")
    first = pd.Timestamp(start, tz="UTC")
    last = min(now.floor("h"), pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23))
    stats = _store(
        db,
        coords,
        pd.concat(parts, ignore_index=True),
        ARCHIVE_SOURCE,
        now,
        first=first,
        last=last,
        cancel=cancel,
    )
    if progress:
        progress(100, "Đã lưu dữ liệu theo giờ")
    return stats


def cached(db, lat, lon):
    coords = dp.location(lat, lon)
    # Cache is optional. A bad snapshot must not block history, model loading or refresh.
    try:
        snapshot = weather_store.cached(db, coords)
        if not snapshot:
            return {}
        current = snapshot["current"]
        forecast = snapshot.get("forecast", [])
        if not isinstance(forecast, list) or not isinstance(snapshot.get("sky", {}), dict):
            return {}
        if pd.isna(pd.Timestamp(snapshot["updated"]).tz_convert("UTC")):
            return {}
        for row in (current, *forecast):
            if pd.isna(pd.Timestamp(row["Timestamp"]).tz_convert("UTC")):
                return {}
            for key in dp.LIVE_COLUMNS[1:]:
                value = row.get(key)
                if value is not None:
                    low, high = dp.RANGES[key]
                    if not math.isfinite(value) or not low <= value <= high:
                        return {}
        if current.get("Temperature") is None or current.get("Humidity") is None:
            return {}
        return snapshot
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError, RecursionError):
        return {}


def current(db, lat, lon):
    """Giữ riêng bản tin API và dự báo. Lịch sử chỉ nhận giờ ≤ cả hai đồng hồ."""
    coords = dp.location(lat, lon)
    raw, hourly = weather_api.live(coords)
    now = _now()
    observation = dp.normalize(raw, live=True).dropna(subset=dp.REQUIRED)
    if len(observation) != 1:
        raise ValueError("Open-Meteo thiếu mốc giờ, nhiệt độ hoặc độ ẩm hiện tại.")
    reference = observation.iloc[0].Timestamp
    live = dp.normalize(hourly, live=True)
    past, _, _ = dp.history(live, min(now, reference))
    future = live[live.Timestamp > reference].sort_values("Timestamp").drop_duplicates("Timestamp")
    snapshot = {
        "current": dp.as_record(observation.iloc[0]),
        "sky": raw.attrs.get("sky", {}),
        "forecast": [dp.as_record(row) for _, row in future.head(48).iterrows()],
        "source": weather_store.LIVE_SOURCE,
        "updated": now.isoformat(),
    }
    weather_store.save(db, coords, past, weather_store.LIVE_SOURCE, snapshot=snapshot)
    return snapshot
