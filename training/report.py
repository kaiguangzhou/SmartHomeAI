"""Write the numerical results, charts and a Vietnamese explanation together."""

import json
from pathlib import Path

import pandas as pd

from ai.model import BATCH, HIDDEN, PATIENCE
from ai.preprocessing import TARGETS

from .charts import VN, comparison_chart, loss_chart, vi

LABELS = {"Temperature": "Nhiệt độ (°C)", "Humidity": "Độ ẩm (điểm %)"}


def _date(iso):
    return pd.Timestamp(iso).strftime("%d/%m/%Y %H:%M")


def _periods(report):
    rows = []
    for key, name in (("train", "Huấn luyện"), ("validation", "Xác thực"), ("test", "Kiểm thử")):
        split = report["splits"][key]
        rows.append(
            f"| {name} | {vi(split['count'])} | {_date(split['start'])} | {_date(split['end'])} |"
        )
    return "\n".join(rows)


def _metrics(report):
    lines = []
    for key, name in LABELS.items():
        score = report["metrics"][key]
        ref = score["baseline_mae"]
        change = f"{vi(100 * (1 - score['mae'] / ref), 1)}%" if ref else "—"
        lines.append(
            f"| {name} | {vi(score['mae'], 3)} | {vi(ref, 3)} | {change} "
            f"| {vi(score['rmse'], 3)} | {vi(score['baseline_rmse'], 3)} |"
        )
    return "\n".join(lines)


def _outliers(rows):
    lines = []
    for key, name in LABELS.items():
        error = (rows["pred_" + key] - rows[key]).abs()
        worst = rows.loc[error.idxmax()]
        instant = pd.Timestamp(worst.Timestamp).tz_convert(VN).strftime("%d/%m/%Y %H:%M")
        lines.append(
            f"| {name} | {vi(error.quantile(0.95), 2)} | {vi(error.max(), 2)} | {instant} | "
            f"{vi(worst['baseline_' + key], 2)} | {vi(worst['pred_' + key], 2)} | {vi(worst[key], 2)} |"
        )
    return "\n".join(lines)


def _markdown(report, rows, source):
    history, best = report["history"], report["best_epoch"]
    scores = report["metrics"]
    return f"""# Dự báo nhiệt độ và độ ẩm ngoài trời sau 1 giờ

Trên **{vi(len(rows))} mốc kiểm thử**, sai số tuyệt đối trung bình của LSTM là **{vi(scores["Temperature"]["mae"], 2)} °C** và **{vi(scores["Humidity"]["mae"], 2)} điểm phần trăm độ ẩm**. Mỗi dự báo dựa trên 24 giờ đã biết gần nhất.

{source}

## Đối chiếu với cách giữ nguyên giá trị giờ trước

| Đại lượng | MAE LSTM | MAE giờ trước | Mức giảm MAE | RMSE LSTM | RMSE giờ trước |
|---|---:|---:|---:|---:|---:|
{_metrics(report)}

MAE là trung bình độ lớn sai số. RMSE là căn bậc hai của trung bình bình phương sai số nên nhạy hơn với các lần dự báo sai nhiều. Cả hai càng thấp càng tốt. Mức giảm MAE lấy cách giữ nguyên giá trị giờ trước làm mốc. Độ ẩm từ 70% lên 73% tương ứng chênh lệch 3 điểm phần trăm.

## Những lần dự báo sai nhiều

| Đại lượng | Phân vị 95% của sai số tuyệt đối | Sai số lớn nhất | Thời điểm sai lớn nhất (UTC+7) | Giờ trước | Dự báo | Thực tế |
|---|---:|---:|---|---:|---:|---:|
{_outliers(rows)}

Khoảng 95% sai số tuyệt đối trong tập kiểm thử nằm dưới hoặc bằng phân vị 95%. Mức này chỉ mô tả dữ liệu đã kiểm thử. Khi thời tiết thay đổi mạnh trong một giờ, diễn biến của 24 giờ trước có thể không đủ để dự báo chính xác.

![Nhiệt độ dự báo và thực tế, kèm MAE theo giờ](temperature.png)

![Độ ẩm dự báo và thực tế, kèm MAE theo giờ](humidity.png)

Đồ thị đường hiển thị phần đầu kỳ kiểm thử, tối đa bảy ngày. Các cột bên dưới dùng toàn bộ mốc kiểm thử, nhóm theo giờ Việt Nam. Màu cam biểu diễn cách giữ nguyên giá trị giờ trước.

## Cách kiểm thử

| Tập | Số giờ đích | Từ (UTC) | Đến (UTC) |
|---|---:|---|---|
{_periods(report)}

1. Lấy 24 giờ liên tiếp trước mỗi giờ đích. Bỏ cửa sổ có giờ bị thiếu hay cặp giá trị không hợp lệ. Chia các giờ đích ban đầu theo thời gian với tỷ lệ 70% huấn luyện, 15% xác thực và 15% kiểm thử.
2. Tính trung bình và độ lệch chuẩn của hai biến từ phần huấn luyện, kể cả 24 giờ đầu vào ban đầu. Dùng các tham số này cho mọi tập. Không dùng dự báo tương lai từ API làm đặc trưng.
3. Huấn luyện LSTM một lớp, {HIDDEN} đơn vị ẩn. Mỗi giờ có hai giá trị chuẩn hóa, hai mức thay đổi trong cửa sổ và bốn đặc trưng sin/cos theo chu kỳ 24 và 12 giờ. Kết hợp trạng thái cuối với đầu vào giờ gần nhất để học phần thay đổi so với giờ trước. Khi trả về đơn vị gốc, giới hạn độ ẩm trong khoảng 0–100%.
4. Chọn epoch có MSE xác thực thấp nhất trước khi chấm điểm kiểm thử. Mỗi bước kiểm thử dự báo đúng một giờ. Giá trị thực của giờ vừa qua được phép làm đầu vào cho bước kế tiếp. Các cửa sổ có thể dùng chung lịch sử, nhưng giờ đích của ba tập không giao nhau.
5. Khi đánh giá lại, giữ nguyên trọng số, tham số chuẩn hóa và mốc cuối tập xác thực. Dữ liệu mới sau mốc này có thể làm số giờ kiểm thử tăng lên.

## Quá trình học

Mô hình chạy trên CPU với AdamW, tốc độ học ban đầu 0,003, lô {BATCH} mẫu và hạt giống ngẫu nhiên {report["seed"]}. Giảm một nửa tốc độ học sau hai epoch liên tiếp không cải thiện, dừng sớm nếu đạt {PATIENCE} epoch như vậy. Trong {len(history)} epoch đã chạy, **epoch {best}** có MSE xác thực nhỏ nhất ({vi(history[best - 1]["val_loss"], 6)}). Đồ thị dùng thang chuẩn hóa chung, còn bảng sai số dùng đơn vị thực.

![Sai số huấn luyện và xác thực theo epoch](loss.png)

## Phạm vi sử dụng

- Đánh giá này chỉ phản ánh một giai đoạn lịch sử và một nguồn dữ liệu. Kết quả ở địa điểm, mùa hoặc nguồn khác cần được kiểm tra riêng.
- Dữ liệu thời tiết ngoài trời không đại diện trực tiếp cho cảm biến trong phòng. Mô hình không sử dụng mưa, gió hay áp suất và không tự điều khiển thiết bị.
- Kết quả theo từng giờ nằm trong [predictions.csv](predictions.csv). Cột Timestamp là giờ đích UTC. Cột có tiền tố `pred_` là dự báo LSTM, cột có tiền tố `baseline_` là giá trị của giờ trước. [metrics.json](metrics.json) lưu chỉ số, mốc chia tập và lịch sử học.
"""


def write_evaluation(report, destination, source):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    rows = pd.DataFrame(report["predictions"])
    rows.to_csv(destination / "predictions.csv", index=False, encoding="utf-8")
    summary = {k: v for k, v in report.items() if k != "predictions"}
    (destination / "metrics.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    loss_chart(report, destination / "loss.png")
    for name in TARGETS:
        comparison_chart(report, rows, name, destination / f"{name.lower()}.png")
    (destination / "REPORT.md").write_text(_markdown(report, rows, source), encoding="utf-8")
