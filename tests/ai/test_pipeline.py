"""Small synthetic fixtures only. No writes to the shipped model or data."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from threading import Event

import numpy as np
import pandas as pd

from ai.pipeline import evaluate, load_report, predict, train
from ai.preprocessing import WINDOW, Weather


def fixture(n=124):
    hour = np.arange(n) * np.pi / 12
    return pd.DataFrame(
        {
            "Timestamp": pd.date_range("2025-04-01", periods=n, freq="h", tz="UTC"),
            "Temperature": 25 + 4 * np.sin(hour),
            "Humidity": 70 + 9 * np.cos(hour),
        }
    )


class WindowTests(unittest.TestCase):
    def test_split_scaler_and_inputs_exclude_future(self):
        df = fixture()
        df.loc[94:, "Temperature"] = 67.0
        data = Weather.from_frame(df)
        training, validation, test = data.split()
        self.assertEqual([len(training), len(validation), len(test)], [70, 15, 15])
        self.assertTrue(training[-1] < validation[0] < test[0])
        scaler = data.scaler(training)
        np.testing.assert_allclose(scaler["mean"], data.values[:94].mean(axis=0))
        np.testing.assert_allclose(scaler["std"], data.values[:94].std(axis=0))
        x, y = data.examples(validation[:1], scaler)
        self.assertEqual(x.shape, (1, WINDOW, 8))
        self.assertEqual(y.shape, (1, 2))
        np.testing.assert_allclose(
            x[0, :, :2] * scaler["std"] + scaler["mean"], data.values[70:94], atol=1e-5
        )
        self.assertAlmostEqual(y[0, 0] * scaler["std"][0] + scaler["mean"][0], 67, places=4)

    def test_gaps_and_missing_targets_are_skipped(self):
        df = fixture()
        df.loc[75, "Humidity"] = np.nan
        data = Weather.from_frame(df.drop(index=33))
        allowed = data.times[data.targets()].tolist()
        expected = df.Timestamp.iloc[
            list(range(24, 33)) + list(range(58, 75)) + list(range(100, 124))
        ].tolist()
        self.assertEqual(allowed, expected)

    def test_invalid_clock_and_insufficient_data(self):
        df = fixture()
        df.loc[50, "Timestamp"] = df.loc[49, "Timestamp"]
        with self.assertRaises(ValueError):
            Weather.from_frame(df)
        with self.assertRaises(ValueError):
            Weather.from_frame(fixture(71)).split()
        with self.assertRaises(ValueError):
            Weather.from_frame(fixture().drop(columns=["Humidity"]))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.df = fixture()

    def test_roundtrip_and_original_scale_metrics(self):
        progress = []
        report = train(self.df, self.folder, epochs=2, progress=progress.append)
        self.assertEqual([p["epoch"] for p in progress], [1, 2])
        self.assertEqual(progress[-1]["epochs"], 2)
        self.assertEqual(pd.Timestamp(report["trained_at"]).tzname(), "UTC")
        self.assertEqual(report, load_report(self.folder))
        scored = evaluate(self.df, self.folder)
        self.assertEqual(scored, report)
        self.assertEqual(
            report["best_epoch"], 1 + np.argmin([h["val_loss"] for h in report["history"]])
        )
        self.assertEqual(len(scored["predictions"]), 15)
        rows = pd.DataFrame(scored["predictions"])
        for name in ("Temperature", "Humidity"):
            expected = self.df[name].to_numpy()
            delta = expected[109:] - expected[108:-1]
            error = expected[109:] - rows["pred_" + name].to_numpy()
            scores = report["metrics"][name]
            self.assertAlmostEqual(scores["baseline_mae"], np.abs(delta).mean())
            self.assertAlmostEqual(scores["baseline_rmse"], np.sqrt((delta**2).mean()))
            self.assertAlmostEqual(scores["mae"], np.abs(error).mean())
            self.assertAlmostEqual(scores["rmse"], np.sqrt((error**2).mean()))
        answer = predict(self.df.iloc[85:109], self.folder)
        self.assertEqual(answer["target_time"], rows.Timestamp.iloc[0])
        for name in ("Temperature", "Humidity"):
            self.assertAlmostEqual(answer[name], rows["pred_" + name].iloc[0], places=4)
        self.assertEqual(answer["input_time"], self.df.Timestamp.iloc[108].isoformat())
        json.dumps(answer, allow_nan=False)
        json.dumps(report, allow_nan=False)

    def test_fixed_cutoff_on_new_rows_and_invalid_latest_gap(self):
        report = train(self.df, self.folder, epochs=1)
        expanded = evaluate(fixture(144), self.folder)
        self.assertEqual(expanded["splits"]["test"]["count"], 35)
        self.assertEqual(expanded["splits"]["test"]["start"], report["splits"]["test"]["start"])
        self.assertEqual(expanded["history"], report["history"])
        self.assertEqual(report, load_report(self.folder))
        with self.assertRaises(ValueError):
            evaluate(self.df.iloc[:109], self.folder)
        with self.assertRaises(ValueError):
            predict(self.df.drop(110), self.folder)
        self.df.loc[123, "Humidity"] = 101
        with self.assertRaises(ValueError):
            predict(self.df, self.folder)

    def test_test_labels_cannot_change_weights_or_first_test_forecast(self):
        before = train(self.df, self.folder / "first", epochs=2)
        self.df.loc[109:, "Temperature"] = -10.0
        after = train(self.df, self.folder / "second", epochs=2)
        self.assertEqual(before["bundle_sha256"], after["bundle_sha256"])
        self.assertEqual(before["history"], after["history"])
        self.assertNotEqual(before["metrics"], after["metrics"])
        self.assertEqual(
            before["predictions"][0]["pred_Temperature"],
            after["predictions"][0]["pred_Temperature"],
        )

    def test_early_stopping_on_constant_series(self):
        self.df["Temperature"], self.df["Humidity"] = 25.0, 66.0
        report = train(self.df, self.folder, epochs=10)
        self.assertEqual(report["best_epoch"], 1)
        self.assertEqual(len(report["history"]), 6)
        self.assertEqual(report["metrics"]["Humidity"]["mae"], 0)
        self.assertEqual(predict(self.df, self.folder)["Temperature"], 25.0)

    def test_cancel_does_not_overwrite_saved_bundle(self):
        stop = Event()
        train(self.df, self.folder, epochs=1)
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        with self.assertRaises(InterruptedError):
            train(self.df, self.folder, epochs=3, progress=lambda _: stop.set(), cancel=stop)
        with self.assertRaises(InterruptedError):
            train(self.df, self.folder, cancel=stop)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})

    def test_corrupt_scaler_report_and_wrong_weight_structure_rejected(self):
        train(self.df, self.folder, epochs=1)
        scaler_path = self.folder / "scaler.json"
        saved = scaler_path.read_bytes()
        scaler_path.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            predict(self.df, self.folder)
        scaler_path.write_bytes(saved)
        report = load_report(self.folder)
        weights = self.folder / "model.npz"
        np.savez(weights, bad=np.zeros(1))
        report["bundle_sha256"] = hashlib.sha256(saved + weights.read_bytes()).hexdigest()
        (self.folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaises(ValueError):
            predict(self.df, self.folder)
        report["metrics"]["Temperature"]["mae"] = float("nan")
        (self.folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_report(self.folder)
