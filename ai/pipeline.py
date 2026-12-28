"""Public synchronous API. Call train, evaluate and predict from a worker thread."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .artifacts import VERSION, load_bundle, load_report, save_bundle
from .preprocessing import HOUR, TARGETS, WINDOW, Weather

__all__ = ["train", "predict", "evaluate", "load_report"]


def _metrics(actual, estimate):
    error = estimate - actual
    return float(np.mean(np.abs(error))), float(np.sqrt(np.mean(error**2)))


def _score(data, targets, model, scaler, report, cancel=None):
    """Rolling one-step-ahead evaluation. Each origin uses observations up to that hour."""
    from .model import infer

    if not len(targets):
        raise ValueError("Không có cửa sổ kiểm thử hợp lệ sau thời điểm xác thực đã lưu.")
    forecast = infer(model, data.inputs(targets, scaler), scaler, cancel)
    actual, baseline = data.values[targets], data.values[targets - 1]
    metrics = {}
    for k, name in enumerate(TARGETS):
        mae, rmse = _metrics(actual[:, k], forecast[:, k])
        ref_mae, ref_rmse = _metrics(actual[:, k], baseline[:, k])
        metrics[name] = {
            "mae": mae,
            "rmse": rmse,
            "baseline_mae": ref_mae,
            "baseline_rmse": ref_rmse,
        }
    rows = []
    for i, timestamp in enumerate(data.times[targets]):
        row = {"Timestamp": timestamp.isoformat()}
        for k, name in enumerate(TARGETS):
            row[name] = float(actual[i, k])
            row["pred_" + name] = float(forecast[i, k])
            row["baseline_" + name] = float(baseline[i, k])
        rows.append(row)
    report.update(metrics=metrics, predictions=rows)
    report["splits"]["test"] = data.period(targets)
    return report


def train(df, folder, epochs=20, progress=None, cancel=None):
    """Fit only on training data, select by validation MSE and test the best epoch once."""
    if type(epochs) is not int or not 1 <= epochs <= 1000:
        raise ValueError("Số epoch phải là số nguyên từ 1 đến 1000.")
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Đã dừng huấn luyện.")
    data = Weather.from_frame(df)
    training, validation, test = data.split()
    scaler = data.scaler(training)
    from .model import SEED, fit

    model, history, best_epoch = fit(
        data.examples(training, scaler), data.examples(validation, scaler), epochs, progress, cancel
    )
    report = {
        "version": VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "window": WINDOW,
        "horizon": 1,
        "seed": SEED,
        "best_epoch": best_epoch,
        "history": history,
        "splits": {"train": data.period(training), "validation": data.period(validation)},
    }
    _score(data, test, model, scaler, report, cancel)
    save_bundle(folder, model, scaler, report, cancel)
    return report


def evaluate(df, folder):
    """Recompute test scores after the stored validation cutoff without training or writing."""
    data = Weather.from_frame(df)
    model, scaler, report = load_bundle(folder)
    targets = data.targets()
    after = data.times[targets] > pd.Timestamp(scaler["validation_end"])
    return _score(data, targets[after], model, scaler, report)


def predict(df, folder):
    """Forecast exactly one hour beyond the latest complete 24-hour window."""
    data = Weather.from_frame(df)
    model, scaler, _ = load_bundle(folder)
    from .model import infer

    temperature, humidity = infer(model, data.latest(scaler), scaler)[0]
    return {
        "input_time": data.times[-1].isoformat(),
        "target_time": (data.times[-1] + HOUR).isoformat(),
        "Temperature": float(temperature),
        "Humidity": float(humidity),
    }
