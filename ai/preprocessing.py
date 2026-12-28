"""Hourly targets are split by time before fitting any scaling parameters."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

TARGETS = ("Temperature", "Humidity")
WINDOW = 24
HOUR = pd.Timedelta(hours=1)


@dataclass
class Weather:
    times: pd.DatetimeIndex
    values: np.ndarray

    @classmethod
    def from_frame(cls, df):
        required = {"Timestamp", *TARGETS}
        if not isinstance(df, pd.DataFrame) or not required.issubset(df.columns):
            raise ValueError("Cần có đủ các cột Timestamp, Temperature, Humidity.")
        if df.empty or not df.columns.is_unique:
            raise ValueError("Bảng thời tiết trống hoặc trùng tên cột.")
        times = pd.DatetimeIndex(
            pd.to_datetime(df["Timestamp"], format="ISO8601", errors="coerce", utc=True)
        )
        if times.hasnans or not times.equals(times.floor("h")):
            raise ValueError("Thời gian phải hợp lệ và đúng đầu giờ.")
        if not times.is_unique or not times.is_monotonic_increasing:
            raise ValueError("Dữ liệu phải tăng dần theo giờ và không trùng thời điểm.")
        values = (
            df.loc[:, list(TARGETS)]
            .apply(pd.to_numeric, errors="coerce")
            .to_numpy(dtype=np.float64, na_value=np.nan, copy=True)
        )
        # Treat corrupt pairs like missing observations. Never backfill from a future hour.
        valid = np.isfinite(values).all(axis=1) & (values[:, 0] >= -100) & (values[:, 0] <= 80)
        valid &= (values[:, 1] >= 0) & (values[:, 1] <= 100)
        values[~valid] = np.nan
        return cls(times, values)

    def targets(self):
        """Index t is eligible only if all observations t-24 … t are consecutive and valid."""
        candidates = np.arange(WINDOW, len(self.times))
        bad = np.r_[0, np.cumsum(~np.isfinite(self.values).all(axis=1))]
        complete = bad[candidates + 1] == bad[candidates - WINDOW]
        # Unique increasing whole hours make this equality equivalent to no gap.
        consecutive = self.times[WINDOW:] - self.times[:-WINDOW] == WINDOW * HOUR
        return candidates[complete & consecutive]

    def split(self):
        targets = self.targets()
        if len(self.times) < 72 or len(targets) < 48:
            raise ValueError(
                "Cần ít nhất 72 bản ghi theo giờ và 48 cửa sổ hợp lệ "
                "(24 giờ đầu vào và 1 giờ tiếp theo)."
            )
        n = len(targets)
        return np.split(targets, [n * 70 // 100, n * 85 // 100])

    def period(self, targets):
        return {
            "count": len(targets),
            "start": self.times[targets[0]].isoformat(),
            "end": self.times[targets[-1]].isoformat(),
        }

    def scaler(self, train_targets):
        # Include the input history used to predict the first training target.
        rows = self.values[: train_targets[-1] + 1]
        mean, std = np.nanmean(rows, axis=0), np.nanstd(rows, axis=0)
        std[std < 1e-6] = 1
        return {"mean": mean.tolist(), "std": std.tolist()}

    def inputs(self, targets, scaler):
        """No row at index t or later is included in the input for target t."""
        indices = targets[:, None] + np.arange(-WINDOW, 0)
        normalized = (self.values[indices] - scaler["mean"]) / scaler["std"]
        delta = np.diff(normalized, axis=1, prepend=normalized[:, :1])
        angle = self.times.hour.to_numpy()[indices] * (2 * np.pi / 24)
        clock = np.stack(
            [np.sin(angle), np.cos(angle), np.sin(2 * angle), np.cos(2 * angle)], axis=-1
        )
        return np.concatenate([normalized, delta, clock], axis=-1).astype(np.float32)

    def examples(self, targets, scaler):
        inputs = self.inputs(targets, scaler)
        outputs = (self.values[targets] - scaler["mean"]) / scaler["std"]
        return inputs, outputs.astype(np.float32)

    def latest(self, scaler):
        if (
            len(self.times) < WINDOW
            or self.times[-1] - self.times[-WINDOW] != (WINDOW - 1) * HOUR
            or not np.isfinite(self.values[-WINDOW:]).all()
        ):
            raise ValueError("Cần đủ 24 giờ gần nhất liên tiếp với nhiệt độ và độ ẩm hợp lệ.")
        return self.inputs(np.array([len(self.times)]), scaler)
