"""Model bundles contain small JSON documents and numeric tensors only."""

import hashlib
import io
import json
import math
import os
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .preprocessing import TARGETS, WINDOW

VERSION = 1
MAX_REPORT = 64 * 1024**2


def _checked(condition):
    if not condition:
        raise ValueError("Gói mô hình không hợp lệ hoặc không tương thích.")


def _read(path, limit):
    with path.open("rb") as source:
        blob = source.read(limit + 1)
    _checked(len(blob) <= limit)
    return blob


def _number(value):
    _checked(type(value) in (int, float) and math.isfinite(value))
    return value


def _time(value):
    instant = datetime.fromisoformat(value)
    _checked(
        instant.utcoffset() == timedelta(0)
        and not any((instant.minute, instant.second, instant.microsecond))
    )
    return instant


def _validate_report(report):
    _checked(report["version"] == VERSION and report["window"] == WINDOW)
    _checked(report["horizon"] == 1 and type(report["seed"]) is int)
    _checked(isinstance(report["bundle_sha256"], str) and len(report["bundle_sha256"]) == 64)
    if "trained_at" in report:
        _checked(datetime.fromisoformat(report["trained_at"]).utcoffset() == timedelta(0))
    history = report["history"]
    _checked(isinstance(history, list) and 1 <= len(history) <= 1000)
    for i, row in enumerate(history, start=1):
        _checked(type(row["epoch"]) is int and row["epoch"] == i)
        _checked(_number(row["loss"]) >= 0 and _number(row["val_loss"]) >= 0)
    _checked(
        type(report["best_epoch"]) is int
        and report["best_epoch"] == min(history, key=lambda row: row["val_loss"])["epoch"]
    )
    for key in TARGETS:
        for metric in ("mae", "rmse", "baseline_mae", "baseline_rmse"):
            _checked(_number(report["metrics"][key][metric]) >= 0)
    previous = None
    for key in ("train", "validation", "test"):
        info = report["splits"][key]
        start, end = _time(info["start"]), _time(info["end"])
        _checked(start <= end and (previous is None or previous < start))
        _checked(
            type(info["count"]) is int
            and 0 < info["count"] <= 1 + (end - start) // timedelta(hours=1)
        )
        previous = end
    test = report["splits"]["test"]
    predictions = report["predictions"]
    _checked(isinstance(predictions, list) and len(predictions) == test["count"])
    _checked(predictions[0]["Timestamp"] == test["start"])
    _checked(predictions[-1]["Timestamp"] == test["end"])
    previous = None
    for row in predictions:
        stamp = _time(row["Timestamp"])
        _checked(previous is None or previous < stamp)
        previous = stamp
        for prefix in ("", "pred_", "baseline_"):
            _checked(abs(_number(row[prefix + "Temperature"])) <= 1000)
            _checked(0 <= _number(row[prefix + "Humidity"]) <= 100)


def load_report(folder):
    """Validate report contents before passing them to any GUI widget."""
    try:
        report = json.loads(_read(Path(folder) / "report.json", MAX_REPORT))
        _validate_report(report)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError) as exc:
        raise ValueError("Báo cáo mô hình bị hỏng hoặc không tương thích.") from exc
    return report


def _weights(blob, model):
    """Read our own NPZ layout with bounded dimensions and no object deserialization."""
    import torch

    tensors = {}
    template = model.state_dict()
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        _checked(sorted(archive.namelist()) == sorted(name + ".npy" for name in template))
        for name, tensor in template.items():
            item = archive.getinfo(name + ".npy")
            _checked(item.file_size <= tensor.numel() * 4 + 1024)
            _checked(item.compress_type == zipfile.ZIP_STORED)
            with archive.open(item) as stream:
                _checked(np.lib.format.read_magic(stream) == (1, 0))
                shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream)
                _checked(shape == tuple(tensor.shape) and not fortran and dtype == "<f4")
                array = np.frombuffer(stream.read(), dtype="<f4").reshape(shape)
                _checked(np.isfinite(array).all())
                tensors[name] = torch.from_numpy(array.astype(np.float32, copy=True))
    model.load_state_dict(tensors)
    return model.eval()


def load_bundle(folder):
    from .model import new_model

    folder = Path(folder)
    report = load_report(folder)
    try:
        scale_blob = _read(folder / "scaler.json", 4096)
        weight_blob = _read(folder / "model.npz", 1024**2)
        _checked(hashlib.sha256(scale_blob + weight_blob).hexdigest() == report["bundle_sha256"])
        scaler = json.loads(scale_blob)
        _checked(scaler["version"] == VERSION and scaler["columns"] == list(TARGETS))
        _checked(scaler["validation_end"] == report["splits"]["validation"]["end"])
        for key in ("mean", "std"):
            _checked(isinstance(scaler[key], list) and len(scaler[key]) == 2)
            for number in scaler[key]:
                _checked(abs(_number(number)) <= 100 and (key != "std" or number >= 1e-6))
        model = _weights(weight_blob, new_model())
    except (
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
        zipfile.BadZipFile,
        RuntimeError,
        EOFError,
        RecursionError,
    ) as exc:
        raise ValueError("Không thể nạp gói LSTM. Kiểm tra đủ ba tệp cùng phiên bản.") from exc
    return model, scaler, report


def save_bundle(folder, model, scaler, report, cancel):
    from .model import check_cancel

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = io.BytesIO()
    np.savez(
        data, **{k: v.detach().cpu().numpy().astype("<f4") for k, v in model.state_dict().items()}
    )
    weights = data.getvalue()
    metadata = dict(
        scaler,
        columns=list(TARGETS),
        version=VERSION,
        validation_end=report["splits"]["validation"]["end"],
    )
    scale = json.dumps(metadata, indent=2, allow_nan=False).encode()
    report["bundle_sha256"] = hashlib.sha256(scale + weights).hexdigest()
    _validate_report(report)
    document = json.dumps(report, separators=(",", ":"), allow_nan=False).encode()
    _checked(len(document) <= MAX_REPORT)
    files = {"model.npz": weights, "scaler.json": scale, "report.json": document}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        for name, contents in files.items():
            (Path(tmp) / name).write_bytes(contents)
        check_cancel(cancel)
        # The report (including a digest of the other files) is committed last.
        for name in files:
            os.replace(Path(tmp) / name, folder / name)
