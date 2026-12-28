"""Headless charts for the command-line evaluation report."""

from datetime import timedelta, timezone

import matplotlib.dates as mdates
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

VN = timezone(timedelta(hours=7))
INK = "#12273f"
MUTED = "#48617a"
GRID = "#d7e2e8"
TEAL = "#00796f"
BLUE = "#2259b7"
AMBER = "#b44a13"


def vi(number, decimals=0):
    """Vietnamese separators for presentation only. CSV and JSON keep numeric values."""
    return f"{number:,.{decimals}f}".translate(str.maketrans(".,", ",."))


def _figure(title, subtitle, height):
    fig = Figure(figsize=(12, height), dpi=160, facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(0.075, 1 - 0.49 / height, title, fontsize=20, color=INK, weight="bold")
    fig.text(0.075, 1 - 0.84 / height, subtitle, fontsize=11.5, color=MUTED)
    return fig


def _axis(fig, box):
    ax = fig.add_axes(box)
    ax.tick_params(axis="both", labelsize=10.5, colors=MUTED, length=0, pad=8)
    ax.yaxis.grid(color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(
        mticker.FuncFormatter(lambda x, _: vi(x, 2).rstrip("0").rstrip(","))
    )
    for side in ["left", "right", "top"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    return ax


def _legend(ax, location, ncol):
    ax.legend(
        frameon=False,
        ncol=ncol,
        loc="lower right",
        bbox_to_anchor=location,
        fontsize=10.5,
        labelcolor=INK,
        handlelength=2.5,
        borderaxespad=0,
        columnspacing=1.5,
    )


def loss_chart(report, destination):
    history = pd.DataFrame(report["history"])
    best = report["best_epoch"]
    value = history["val_loss"].iloc[best - 1]
    subtitle = f"Chọn trọng số ở epoch {best} trong {len(history)} epoch theo MSE xác thực thấp nhất ({vi(value, 5)})."
    fig = _figure("Sai số huấn luyện và xác thực", subtitle, 5.7)
    ax = _axis(fig, [0.082, 0.16, 0.87, 0.55])
    ax.plot(
        history["epoch"],
        history["loss"],
        "o-",
        markersize=4,
        color=TEAL,
        lw=2.2,
        label="Huấn luyện",
    )
    ax.plot(
        history["epoch"],
        history["val_loss"],
        "o-",
        markersize=4,
        color=BLUE,
        lw=2.2,
        label="Xác thực",
    )
    ax.axvline(best, ls="--", color=AMBER, lw=1.2, alpha=0.8)
    ax.scatter(
        best,
        value,
        marker="D",
        s=75,
        color=AMBER,
        edgecolor="white",
        linewidth=1.2,
        zorder=4,
        label=f"Epoch {best}",
    )
    ticks = history["epoch"].to_numpy()
    ax.set_xticks(
        ticks if len(ticks) <= 20 else np.unique(np.linspace(1, len(ticks), 11, dtype=int))
    )
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: vi(x, 3)))
    ax.set_xlabel("Epoch", color=MUTED, labelpad=12, fontsize=11)
    ax.margins(x=0.015, y=0.13)
    ax.text(
        0,
        1.075,
        "MSE trên dữ liệu chuẩn hóa",
        color=INK,
        weight="bold",
        transform=ax.transAxes,
        fontsize=12,
    )
    _legend(ax, (1, 1.04), 3)
    fig.savefig(destination)


def comparison_chart(report, rows, name, destination):
    """Show an unselected early interval, then aggregate *all* test errors by hour."""
    temperature = name == "Temperature"
    title = "Nhiệt độ" if temperature else "Độ ẩm tương đối"
    unit = "°C" if temperature else "%RH"
    error_unit = "°C" if temperature else "điểm %"
    color = TEAL if temperature else BLUE
    baseline, prediction = "baseline_" + name, "pred_" + name
    stats = report["metrics"][name]
    subtitle = (
        f"MAE trên {vi(len(rows))} giờ kiểm thử    •    LSTM  {vi(stats['mae'], 2)} {error_unit}"
        f"    •    Giữ nguyên giá trị giờ trước  {vi(stats['baseline_mae'], 2)} {error_unit}"
    )
    fig = _figure(f"{title} sau 1 giờ", subtitle, 7.6)
    ax = _axis(fig, [0.076, 0.50, 0.88, 0.295])
    frame = rows.copy()
    frame.index = pd.to_datetime(frame["Timestamp"], utc=True).dt.tz_convert(VN)
    start, end = frame.index[0], min(frame.index[-1], frame.index[0] + pd.Timedelta(hours=167))
    sample = frame.reindex(pd.date_range(start, end, freq="h"))
    ax.plot(sample.index, sample[name], color=INK, lw=2, label="Thực tế")
    ax.plot(sample.index, sample[prediction], color=color, lw=1.8, ls=(0, (4, 1.4)), label="LSTM")
    ax.plot(sample.index, sample[baseline], color=AMBER, lw=1.3, ls=":", label="Giờ trước")
    ax.text(
        0,
        1.095,
        f"{len(sample)} giờ đầu kỳ kiểm thử ({unit})",
        color=INK,
        weight="bold",
        transform=ax.transAxes,
        fontsize=12,
    )
    _legend(ax, (1, 1.04), 3)
    ax.margins(x=0.005, y=0.09)
    if len(sample) > 48:
        ax.xaxis.set_major_locator(mdates.DayLocator(tz=VN))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m", tz=VN))
    else:
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(tz=VN, minticks=3, maxticks=7))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %Hh", tz=VN))
    ax.yaxis.set_major_locator(mticker.MaxNLocator(nbins=5))

    hourly = _axis(fig, [0.076, 0.145, 0.88, 0.205])
    for key, shade, offset in ((prediction, color, -0.19), (baseline, AMBER, 0.19)):
        error = (frame[key] - frame[name]).abs()
        by_hour = error.groupby(frame.index.hour).mean()
        hourly.bar(by_hour.index + offset, by_hour, width=0.36, color=shade)
    hourly.set_xticks(np.arange(24))
    hourly.set_xlim(-0.6, 23.6)
    hourly.set_ylim(bottom=0)
    hourly.yaxis.set_major_locator(mticker.MaxNLocator(nbins=4))
    hourly.text(
        0,
        1.14,
        f"MAE theo giờ trong ngày trên toàn bộ tập kiểm thử ({error_unit})",
        color=INK,
        weight="bold",
        transform=hourly.transAxes,
        fontsize=12,
    )
    fig.text(
        0.076,
        0.038,
        "Cả hai biểu đồ dùng giờ Việt Nam (UTC+7). Mỗi dự báo sử dụng 24 giờ đã biết.",
        color=MUTED,
        fontsize=10.5,
    )
    fig.savefig(destination)
