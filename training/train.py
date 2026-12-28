"""Train or re-evaluate from the SmartHomeAI root with python -m training.train."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

from ai.pipeline import evaluate, train

from .charts import vi
from .report import write_evaluation

# Only attribute the original, unmodified snapshot to Open-Meteo.
HCM_SHA256 = "f30c3e1f07f6c8586a12d97dae9fae139d3b3059a5c2efe47ac73f1bbf809418"


def show_progress(row):
    print(
        f"Epoch {row['epoch']:3d}/{row['epochs']}    MSE {row['loss']:.6f}    "
        f"Validation {row['val_loss']:.6f}",
        flush=True,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Huấn luyện và kiểm thử LSTM dự báo sau 1 giờ.")
    parser.add_argument("--csv", type=Path, default=Path("data/hcm.csv"))
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path("models/run"),
        help="Thư mục chứa model.npz, scaler.json và report.json.",
    )
    parser.add_argument("--evaluation", type=Path, default=Path("evaluation/run"))
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument(
        "--evaluate-only",
        action="store_true",
        help="Nạp mô hình đã lưu, chỉ ghi lại báo cáo và biểu đồ.",
    )
    options = parser.parse_args(argv)
    frame = pd.read_csv(options.csv)
    if options.evaluate_only:
        report = evaluate(frame, options.folder)
    else:
        report = train(frame, options.folder, epochs=options.epochs, progress=show_progress)
    checksum = hashlib.sha256()
    with options.csv.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            checksum.update(block)
    digest = checksum.hexdigest()
    if not options.evaluate_only:
        # Never carry a stale city over from a previous run in the same folder.
        location = options.folder / "location.json"
        if digest == HCM_SHA256:
            location.write_text(json.dumps({"coordinates": [10.8231, 106.6297]}), encoding="utf-8")
        else:
            location.unlink(missing_ok=True)
    source = f"Dữ liệu kiểm thử lấy từ tệp CSV có {vi(len(frame))} dòng."
    if digest == HCM_SHA256:
        source = (
            f"Bộ dữ liệu TP.HCM kèm ứng dụng gồm {vi(len(frame))} dòng theo giờ từ "
            "[Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Tệp `data/SOURCE.md` ghi nguồn và cách thu thập. "
            "Giá trị thực tế trong báo cáo là dữ liệu thời tiết lịch sử trên lưới của nhà cung cấp."
        )
    source += f"\n\nSHA-256 của CSV `{digest}`."
    write_evaluation(report, options.evaluation, source)
    print(json.dumps(report["metrics"], indent=2))
    print(options.evaluation / "REPORT.md")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, ArithmeticError) as exc:
        sys.exit(str(exc))
