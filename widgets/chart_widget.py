"""Time on the X axis is hours since the epoch. Ticks use Vietnam time."""

from datetime import datetime

import numpy as np
import pandas as pd
import pyqtgraph as pg
from widgets.theme import ThemeManager
from PyQt5.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QLinearGradient, QPen
from PyQt5.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from core.climate import VN
from ui.panels import caption, layout
from widgets.drawing import MINT, MUTED, WHITE, box, color, font, label, painter
from widgets.glass_card import GlassCard


class Hours(pg.AxisItem):
    def tickStrings(self, values, scale, spacing):
        try:
            return [
                datetime.fromtimestamp(t * 3600, VN).strftime(
                    "%H:%M" if spacing < 10 else ("%d/%m" if spacing >= 24 else "%d/%m %Hh")
                )
                for t in values
            ]
        except (OSError, ValueError, OverflowError):
            return []


class Legend(QWidget):
    def __init__(self, pair, tint):
        super().__init__()
        self.tint = tint
        self.labels = []
        self.setFixedSize(131 if pair else 94, 19)

    def set_items(self, *names):
        self.labels = names
        self.update()

    def paintEvent(self, event):
        p = painter(self)
        x = self.width()
        for i, text in reversed(list(enumerate(self.labels))):
            width = 80 if text == "Validation" else 58 if len(self.labels) > 1 else 90
            x -= width
            label(
                p,
                QRectF(x, 0, width, 19),
                "● " + ThemeManager.translate(text),
                10,
                self.tint if i == 0 and "API" not in text else MINT,
                True,
                Qt.AlignRight,
            )
            x -= 4
        p.end()


class Probe(QWidget):
    """Mouse-transparent chart overlay. Only redraw while a data point is selected."""

    def __init__(self, graph, title, loss):
        super().__init__(graph.viewport())
        self.graph = graph
        self.loss = loss
        self.unit = " °C" if "°C" in title or "Temp" in title else " %" if not loss else ""
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self.x = np.array([])
        self.points = []
        graph.viewport().installEventFilter(self)
        graph.scene().sigMouseMoved.connect(self.inspect)
        graph.getViewBox().sigRangeChanged.connect(self.hide)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Leave, QEvent.Hide, QEvent.Resize, QEvent.Wheel):
            self.hide()
        return False

    def inspect(self, pos):
        view = self.graph.getViewBox()
        if not len(self.x) or not view.sceneBoundingRect().contains(pos):
            self.hide()
            return
        value = view.mapSceneToView(pos).x()
        i = min(int(self.x.searchsorted(value)), len(self.x)-1)
        if i and abs(self.x[i-1]-value) < abs(self.x[i]-value):
            i -= 1
        if not self.loss and abs(value-self.x[i]) > .55:
            self.hide()
            return
        key = self.x[i]
        self.lines = [f"Epoch {key:.0f}" if self.loss else
                      datetime.fromtimestamp(key*3600, VN).strftime("%d %b %Y  %H:%M  ICT")]
        self.points = []
        for name, values, tint in self.series:
            if np.isfinite(values[i]):
                position = view.mapViewToScene(QPointF(key, float(values[i])))
                self.points.append((QPointF(self.graph.mapFromScene(position)), tint))
                v = f"{values[i]:.5f}" if self.loss else f"{values[i]:.2f}{self.unit}"
                self.lines.append(f"{name}    {v}")
        if not self.points:
            self.hide()
            return
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.update()

    def paintEvent(self, event):
        p = painter(self)
        point = self.points[0][0]
        p.setPen(QPen(color(WHITE, .55), 1, Qt.DashLine))
        p.drawLine(QPointF(point.x(), 0), QPointF(point.x(), self.height()))
        p.drawLine(QPointF(0, point.y()), QPointF(self.width(), point.y()))
        for pt, tint in self.points:
            p.setPen(QPen(color(WHITE), 1.2))
            p.setBrush(color(tint))
            p.drawEllipse(pt, 4, 4)
        width = min(164, self.width()-4)
        height = 12 + len(self.lines)*17
        x = point.x()+12 if point.x()+width+14 < self.width() else max(2,point.x()-width-12)
        y = max(2,min(self.height()-height-2,point.y()-height/2))
        box(p, QRectF(x,y,width,height), 9, color(ThemeManager.current.surface,.98), color(WHITE,.22))
        for i, text in enumerate(self.lines):
            label(p, QRectF(x+9,y+6+i*17,width-16,17), text, 11,
                  WHITE if i==0 else self.points[i-1][1], True)
        p.end()


class Chart(GlassCard):
    def __init__(self, ctrl, title, tint, pair=False, loss=False):
        super().__init__(ctrl, shadow=False)
        self.tint = tint
        self.series_title = title
        self.loss = loss
        self.pair = pair
        self.setMinimumHeight(161)
        col = layout(QVBoxLayout, self, 1, (11, 10, 12, 7))
        top = layout(QHBoxLayout, margins=(5, 0, 5, 0))
        top.addWidget(caption(title, 12 if pair else 14), 1)
        self.legend = Legend(pair, tint)
        top.addWidget(self.legend)
        col.addLayout(top)
        axes = {} if loss else {"bottom": Hours(orientation="bottom")}
        self.graph = pg.PlotWidget(background=None, axisItems=axes)
        self.graph.setMinimumSize(0, 0)
        self.graph.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.graph.setStyleSheet("background:transparent; border:none;")
        self.graph.viewport().setAutoFillBackground(False)
        self.graph.setAttribute(Qt.WA_TranslucentBackground, True)
        self.graph.setMenuEnabled(False)
        self.graph.hideButtons()
        self.graph.showGrid(x=True, y=True, alpha=0.14)
        self.graph.setCursor(Qt.CrossCursor)
        self.graph.setAccessibleDescription("Scroll to zoom · Drag to pan · Right-click to reset")
        self.probe = Probe(self.graph, title, loss)
        for name in ("left", "bottom"):
            axis = self.graph.getAxis(name)
            axis.setPen(pg.mkPen("#6680AA80"))
            axis.setTextPen(pg.mkPen("#baccec"))
            axis.setStyle(tickFont=font(10), tickLength=-3, autoExpandTextSpace=True)
        self.graph.getAxis("bottom").setStyle(tickTextWidth=58)
        self.graph.getAxis("left").setWidth(39)
        self.graph.scene().sigMouseClicked.connect(self.reset)
        col.addWidget(self.graph, 1)
        self.period = caption("", 10, False, MUTED)
        self.period.setAlignment(Qt.AlignCenter)
        col.addWidget(self.period)
        self.draw([], [])

    def recolor(self,palette):
        self.tint = self.legend.tint = (palette.chart_humidity if "%" in self.series_title else palette.chart_temperature)
        for name in ("left","bottom"):
            axis = self.graph.getAxis(name)
            axis.setTextPen(pg.mkPen(palette.text_secondary))
            axis.setPen(pg.mkPen(palette.border))
        for i,line in enumerate(self.graph.listDataItems()):
            pen = pg.mkPen(line.opts["pen"])
            pen.setColor(color(self.tint if not i else palette.accent))
            line.setPen(pen)
            if line.opts.get("fillLevel") is not None:
                line.setBrush(color(self.tint,.12))

    def reset(self, event):
        if event.button() == Qt.RightButton:
            self.graph.autoRange()

    def draw(self, x, y, other=None, source="History"):
        self.probe.hide()
        self.probe.x = np.array([])
        self.probe.series = []
        self.graph.clear()
        if not len(x) or not np.isfinite(y).any():
            self.legend.set_items("No data")
            self.period.setText("No forecast available" if "API" in source else "Waiting for data")
            return
        if self.loss:
            self.period.setText("Epoch   ·   Scaled MSE")
        else:
            t = pd.to_datetime(x, utc=True)
            x = np.asarray(t.astype("int64"), dtype=float) / 3.6e12
            t = t.tz_convert(VN)
            self.period.setText(
                t[0].strftime("%d %b %H:%M")
                + "  –  "
                + t[-1].strftime("%d %b %Y %H:%M")
                + "  ·  UTC+7"
            )
        if self.pair:
            first, second = ("Train", "Validation") if self.loss else ("Actual", "LSTM")
            self.legend.set_items(first, second)
        else:
            self.legend.set_items(source)
        self.probe.x = np.asarray(x)
        api = "API" in source
        for values, tint in [(y, self.tint), (other, MINT)]:
            if values is None:
                continue
            v = np.asarray(values, dtype=float)
            tint = ThemeManager.resolve(tint)
            name = self.legend.labels[len(self.probe.series)]
            self.probe.series.append((name, v, tint))
            dashed = api or (self.pair and not self.loss and len(self.probe.series) == 2)
            pen = pg.mkPen(tint, width=1.9, style=Qt.DashLine if dashed else Qt.SolidLine)
            args = dict(pen=pen, antialias=True, connect="finite")
            if len(v) < 3:
                args.update(symbol="o", symbolSize=6, symbolBrush=tint)
            if not self.pair and not api:
                floor = np.nanmin(v) - .06 * max(1, np.nanmax(v) - np.nanmin(v))
                fill = QLinearGradient(0, floor, 0, np.nanmax(v))
                fill.setColorAt(0, color(tint, .025))
                fill.setColorAt(1, color(tint, .39))
                args.update(fillLevel=floor, brush=QBrush(fill))
            xs = np.array(x)
            if not self.loss:
                jumps = np.where(np.diff(xs) > 1.01)[0] + 1
                v = np.insert(v, jumps, np.nan)
                xs = np.insert(xs, jumps, xs[jumps] - 0.5)
            self.graph.plot(xs, v, **args)
        self.graph.autoRange(padding=0.065)
