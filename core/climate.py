"""Shared application state for the dashboard, Weather, Data and AI pages."""

import json
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pandas as pd
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from core.sky import fresh_observation
from core.task_manager import Tasks

ROOT = Path(__file__).resolve().parents[1]
VN = timezone(timedelta(hours=7))
CITIES = [
    ("Ho Chi Minh City", 10.8231, 106.6297),
    ("Ha Noi", 21.0285, 105.8542),
    ("Da Nang", 16.0544, 108.2022),
    ("Can Tho", 10.0452, 105.7469),
    ("Da Lat", 11.9404, 108.4583),
    ("Nha Trang", 12.2388, 109.1967),
    ("Hue", 16.4637, 107.5909),
    ("Hai Phong", 20.8449, 106.6881),
]

CITY_NAMES_VI = ("TP. Hồ Chí Minh", "Hà Nội", "Đà Nẵng", "Cần Thơ", "Đà Lạt",
                 "Nha Trang", "Huế", "Hải Phòng")


INTERVALS = (0, 10, 15, 30, 60, 180)
OBSERVATION_TTL = timedelta(minutes=45)


def is_current(row, now=None):
    try:
        observed = datetime.fromisoformat(row["Timestamp"])
        elapsed = (now or datetime.now(timezone.utc)) - observed
        return timedelta(0) <= elapsed <= OBSERVATION_TTL
    except (KeyError, ValueError, TypeError):
        return False


def stamp(value, fmt="%d %b %Y · %H:%M"):
    return pd.Timestamp(value).tz_convert(VN).strftime(fmt) if value else "—"


def age(value):
    if not value:
        return float("inf")
    return (datetime.now(timezone.utc) - pd.Timestamp(value).to_pydatetime()).total_seconds()


def report_r2(rows, key):
    """Coefficient of determination on aligned held-out predictions."""
    from math import isfinite
    if len(rows) < 2:
        return None
    actual = [float(row[key]) for row in rows]
    mean = sum(actual) / len(actual)
    total = sum((x - mean) ** 2 for x in actual)
    if not total or not isfinite(total):
        return None
    residual = sum((float(row["pred_" + key]) - x) ** 2 for row, x in zip(rows, actual))
    score = 1 - residual / total
    return score if isfinite(score) else None


def validated_report(report):
    # Check dimensions before handing data loaded from disk to paint callbacks.
    if not report["predictions"] or not report["history"]:
        raise ValueError("Empty model report")
    for key in ("Temperature", "Humidity"):
        for name in ("mae", "rmse", "baseline_mae", "baseline_rmse"):
            float(report["metrics"][key][name])
        for item in report["predictions"]:
            pd.Timestamp(item["Timestamp"]).tz_convert(VN)
            float(item[key])
            float(item["pred_" + key])
    for item in report["history"]:
        for k in ("epoch", "loss", "val_loss"):
            float(item[k])
    int(report["window"])
    int(report["best_epoch"])
    return report


def make_prediction(frame, folder):
    if folder is None or frame.empty:
        return None, ""
    try:
        from ai.pipeline import predict

        return predict(frame, folder), ""
    except (ValueError, OSError, RuntimeError, KeyError, ImportError) as exc:
        return None, str(exc)


class Climate(QObject):
    changed = pyqtSignal()
    weatherUpdated = pyqtSignal()
    locationChanged = pyqtSignal()
    status = pyqtSignal()
    training = pyqtSignal()

    def __init__(self, log):
        super().__init__()
        self.log = log
        self.root = Path(log.path).parent
        self.db = self.root / "weather.sqlite3"
        self.tasks = Tasks()
        self.tasks.done.connect(self._done)
        self.tasks.progress.connect(self._progress)
        self.tasks.changed.connect(self.status)
        try:
            city = tuple(json.loads(log.get("location", "[]")))
        except (TypeError, ValueError):
            city = ()
        self.city = city if city in CITIES else CITIES[0]
        try:
            interval = int(log.get("minutes", "10"))
        except (TypeError, ValueError):
            interval = 30
        self.interval = interval if interval in INTERVALS else 30
        # Expire live labels even during manual refresh or a long training job.
        self.freshness = QTimer(self)
        self.freshness.setInterval(60_000)
        self.freshness.timeout.connect(self.status)
        if log.path != ":memory:":
            self.freshness.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.active = log.path != ":memory:"
        self.auto = False
        self._clear()
        if self.active:
            QTimer.singleShot(0, self.initialize)

    def _clear(self):
        self.frame = pd.DataFrame()
        self.weather, self.prediction, self.report = {}, None, None
        self.api_state, self.detail = "Offline", ""
        self.api_error = False
        self.folder, self.model_error = None, ""
        self.percent, self.message = 0, ""
        self.history = []
        self.failed = False
        self.last_stats = {}
        self.missing = self.gaps = 0
        self.latest = {}
        self.locationChanged.emit()
        self.changed.emit()
        self.status.emit()

    @property
    def key(self):
        return "model." + ".".join(str(v) for v in self.city[1:])

    @property
    def busy(self):
        return self.tasks.current is not None

    @property
    def source_row(self):
        return self.weather.get("current") or self.latest

    @property
    def source_label(self):
        row = self.weather.get("current")
        if not row:
            return "Historical data" if self.latest else "No data"
        if self.api_state == "Online" and fresh_observation(self.weather, datetime.now(timezone.utc)):
            return "Current weather"
        return "Cached weather"

    def notice(self, msg, failed=False):
        self.failed, self.message = failed, str(msg)
        self.status.emit()

    def _start(self, job, func):
        if self.busy:
            return
        self.percent, self.failed, self.message = 0, False, job + "…"
        self.tasks.start(job, func)

    def initialize(self):
        if self.busy:
            return
        self.auto = self.interval > 0
        self.set_timer()
        db = self.db
        coords = self.city[1:]
        saved_path = self.log.get(self.key, "")
        folder = Path(saved_path) if saved_path else None
        if (not folder or not folder.is_dir()) and coords == CITIES[0][1:]:
            default = ROOT / "models" / "hcm"
            folder = default if (default / "location.json").exists() else None

        def work(progress, cancel):
            from services import data_collector as data

            seed = ROOT / "data" / "weather.sqlite3"
            db.parent.mkdir(parents=True, exist_ok=True)
            if not db.exists() and seed.is_file():
                draft = db.with_suffix(".copy")
                shutil.copyfile(seed, draft)
                draft.replace(db)
            data.init_db(db)
            frame = data.read_frame(db, *coords)
            result = dict(_coords=coords, frame=frame, weather=data.cached(db, *coords) or {})
            if folder is not None:
                try:
                    result.update(self._load(folder, frame, coords))
                except Exception as exc:  # noqa: BLE001 - retain the data if a model is corrupt
                    result["model_error"] = str(exc)
            return result

        self._start("Opening data", work)

    def set_timer(self):
        self.timer.stop()
        if self.interval and self.active:
            self.timer.start(self.interval * 60000)

    def configure(self, city, interval):
        if self.busy:
            return
        old = self.city
        try:
            self.log.put_many({"location": json.dumps(city), "minutes": str(interval)})
        except sqlite3.Error as exc:
            self.notice(str(exc), True)
            return
        self.city = tuple(city)
        self.interval = int(interval)
        self.set_timer()
        if self.city != old:
            self._clear()
            self.initialize()
        else:
            self.locationChanged.emit()
            self.notice("Settings saved")

    def refresh(self):
        if self.busy:
            return
        self.api_state = "Connecting"
        self.detail = ""
        coords = self.city[1:]
        folder = self.folder

        def work(progress, cancel):
            from services import data_collector as data

            weather = data.current(self.db, *coords)
            frame = data.read_frame(self.db, *coords)
            pred, err = make_prediction(frame, folder)
            return dict(_coords=coords, weather=weather, frame=frame, prediction=pred, model_error=err)

        self._start("API update", work)

    def largest_gap(self):
        """UTC dates covering the longest internal gap, never an inferred future."""
        if not self.gaps or len(self.frame) < 2:
            return None
        times = self.frame.Timestamp
        idx = int(times.diff().dt.total_seconds().to_numpy()[1:].argmax()) + 1
        first = times.iloc[idx - 1] + timedelta(hours=1)
        last = times.iloc[idx] - timedelta(hours=1)
        return first.date().isoformat(), last.date().isoformat()

    def dataset(self, action, *args):
        coords = self.city[1:]
        folder = self.folder

        def work(progress, cancel):
            from services import data_collector as data

            if action == "Export CSV":
                n = data.export_csv(self.db, *coords, *args)
                return dict(message=f"Exported {n:,} rows")
            if action == "Import CSV":
                stats = data.import_csv(self.db, *coords, *args)
            else:
                stats = data.collect(
                    self.db, *coords, *args, progress=lambda v, s: progress((v, s)), cancel=cancel
                )
            frame = data.read_frame(self.db, *coords)
            pred, err = make_prediction(frame, folder)
            return dict(
                frame=frame,
                prediction=pred,
                model_error=err,
                last_stats=stats,
                message=f"{action} · {stats['rows']:,} rows · {stats['duplicates']:,} duplicates · {stats['missing']:,} missing",
            )

        self._start(action, work)

    @staticmethod
    def _load(folder, frame, coords):
        from ai.artifacts import load_bundle

        path = Path(folder) / "location.json"
        if not path.is_file():
            raise ValueError("Select a model folder containing location.json")
        meta = json.loads(path.read_text(encoding="utf-8"))
        if tuple(meta["coordinates"]) != tuple(coords):
            raise ValueError("This model belongs to another location. Change location in Settings.")
        report = validated_report(load_bundle(folder)[-1])
        pred, err = make_prediction(frame, folder)
        return dict(report=report, prediction=pred, folder=Path(folder), model_error=err)

    def ai(self, action, path=None, epochs=20):
        if self.busy:
            return
        frame, folder, coords = self.frame, self.folder, self.city[1:]
        old_report = self.report
        if action == "Train Model":
            self.history = []

        def work(progress, cancel):
            from ai import pipeline

            if action == "Load Model":
                return self._load(Path(path), frame, coords)
            if action == "Train Model":
                run = (
                    self.root / "models" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6])
                )
                run.mkdir(parents=True)
                try:
                    report = validated_report(
                        pipeline.train(frame, run, epochs=epochs, progress=progress, cancel=cancel)
                    )
                    if cancel.is_set():
                        raise InterruptedError()
                    (run / "location.json").write_text(
                        json.dumps({"coordinates": coords}), encoding="utf-8"
                    )
                    pred, err = make_prediction(frame, run)
                    return dict(
                        folder=run,
                        report=report,
                        prediction=pred,
                        model_error=err,
                        message=f"Best epoch {report['best_epoch']} · {run}",
                    )
                except BaseException:
                    shutil.rmtree(run, ignore_errors=True)
                    raise
            if folder is None:
                raise ValueError("Train or load a model first.")
            if action == "Predict Weather":
                return dict(prediction=pipeline.predict(frame, folder), model_error="")
            if action == "Evaluate Model":
                return dict(report=validated_report(pipeline.evaluate(frame, folder)))
            if action == "Export Results":
                import zipfile

                with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
                    for part in ("metrics", "history", "predictions"):
                        df = (
                            pd.DataFrame(old_report[part])
                            if part != "metrics"
                            else pd.DataFrame(old_report[part]).T
                        )
                        z.writestr(part + ".csv", df.to_csv(index=part == "metrics"))
                    z.writestr(
                        "results.json",
                        json.dumps(
                            {
                                "coordinates": coords,
                                "report": old_report,
                                "prediction": self.prediction,
                            },
                            ensure_ascii=False,
                        ),
                    )
                    for name in ("model.npz", "scaler.json", "report.json", "location.json"):
                        z.write(folder / name, "model/" + name)
                return dict(message="Exported model and results")
            raise ValueError("Unknown action")

        self._start(action, work)

    def _progress(self, item):
        if isinstance(item, dict):
            self.history.append(item)
            self.percent = round(100 * item["epoch"] / item["epochs"])
            self.message = f"Epoch {item['epoch']}/{item['epochs']}  ·  Loss {item['loss']:.5f}  ·  Val {item['val_loss']:.5f}"
            self.training.emit()
        else:
            self.percent, self.message = item
        self.status.emit()

    def _done(self, name, result, error):
        if not error and result.pop("_coords", self.city[1:]) != self.city[1:]:
            return
        if error:
            if name == "API update":
                self.api_state, self.detail = "Offline", error
                self.api_error = not any(word in error.casefold() for word in
                                         ("kết nối", "network", "thời gian chờ", "timeout", "offline"))
            if name == "Predict Weather":
                self.prediction, self.model_error = None, error
            if name == "Train Model":
                self.history = (self.report or {}).get("history", [])
            self.percent = 0
            self.notice(error, True)
        else:
            self.percent = 100
            if "frame" in result:
                df = result["frame"]
                self.latest = {}
                self.gaps = self.missing = 0
                if not df.empty:
                    df = df.copy()
                    df["Timestamp"] = pd.to_datetime(df["Timestamp"], utc=True)
                    result["frame"] = df
                    self.missing = int(df.isna().any(axis=1).sum())
                    self.gaps = max(
                        0,
                        int((df.Timestamp.iloc[-1] - df.Timestamp.iloc[0]).total_seconds() / 3600)
                        + 1
                        - len(df),
                    )
                    self.latest = {k: (None if pd.isna(v) else v) for k, v in df.iloc[-1].items()}
                    self.latest["Timestamp"] = df.Timestamp.iloc[-1].isoformat()
            if "report" in result:
                self.history = result["report"]["history"]
            for key, value in result.items():
                setattr(self, key, value)
            if name == "API update":
                self.api_state = "Online"
                self.api_error = False
            elif name == "Opening data":
                self.api_state = "Cached" if self.weather else "Offline"
            try:
                if "folder" in result and name in ("Load Model", "Train Model"):
                    self.log.put(self.key, str(self.folder))
            except sqlite3.Error as exc:
                self.notice(f"Model loaded but preference not saved: {exc}", True)
            else:
                self.notice(result.get("message", name + " · complete"))
            if name == "API update":
                self.weatherUpdated.emit()
        self.changed.emit()
        if name == "Opening data" and self.auto and not error:
            QTimer.singleShot(0, self.refresh)
