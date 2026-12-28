"""Live dashboard and reusable weather, model and time series cards."""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QPainterPath
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from core.climate import age, stamp
from core.sky import group
from ui.room_panel import RoomPanel
from ui.panels import Actions, DeviceGrid, Recent, caption, draw_entry, layout
from widgets.buttons import Button
from widgets.chart_widget import Chart
from widgets.drawing import BLUE, MINT, SOFT, WHITE, box, color, glow, icon, label, painter
from widgets.glass_card import GlassCard
from widgets.theme import ThemeManager, ERROR, GAP, MUTED, WARN


def fmt(value, unit="", precision=1):
    return "—" if value is None else f"{value:.{precision}f}" + unit


def condition(row):
    code = row.get("WeatherCode")
    if code is None:
        return "Unknown" if "WeatherCode" in row else ("Hourly record" if row else "No weather data")
    if group(code) == "unknown":
        return "Unknown"
    if code == 0:
        return "Clear sky"
    if code <= 2:
        return "Partly cloudy"
    if code == 3:
        return "Overcast"
    if code <= 48:
        return "Fog"
    if code <= 57:
        return "Drizzle"
    if code <= 67:
        return "Rain"
    if code <= 77:
        return "Snow"
    if code <= 82:
        return "Rain showers"
    if code <= 86:
        return "Snow showers"
    return "Thunderstorm"


def selector(items):
    combo = QComboBox()
    combo.addItems(items)
    combo.setFixedHeight(40)
    return combo


def timeline(c):
    p = c.prediction
    if not p:
        return "Model not ready · Train or load" if c.folder is None else "Check model and input data"
    replay = age(p["target_time"]) >= 0 or not c.weather or c.source_label != "Current weather"
    return ("Replay  ·  " if replay else "Target  ·  ") + stamp(p["target_time"])


class Summary(GlassCard):
    def __init__(self, ctrl, ai=False):
        super().__init__(ctrl)
        self.ai = ai
        self.c = ctrl.climate
        self.setFixedHeight(154)
        self.open = Button(
            ctrl,
            "AI Forecast" if ai else "Refresh weather",
            "arrow" if ai else "refresh",
            "glass",
            42,
        )
        self.open.setParent(self)
        self.open.setToolTip(self.open.text())
        self.open.compact = True
        self.open.setFixedWidth(44)
        self.open.clicked.connect(lambda: ctrl.navigate(3) if ai else self.c.refresh())
        if not ai:
            self.credit = QLabel(
                '<a style="text-decoration:none" href="https://open-meteo.com/">Open-Meteo ↗</a>',
                self,
            )
            self.credit.setStyleSheet("font-size:11px")
            self.credit.setOpenExternalLinks(True)
            self.credit.setFixedSize(92, 21)
            self.credit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.c.status.connect(self.sync)
        self.c.changed.connect(self.sync)
        self.sync()

    def sync(self):
        self.open.setEnabled(self.ai or not self.c.busy)
        self.setToolTip(self.c.model_error if self.ai else
                        self.c.detail or "Open-Meteo · Outdoor · Updated " +
                        stamp(self.c.weather.get("updated")) + " ICT")
        self.update()

    def resizeEvent(self, event):
        self.open.move(self.width() - 53, 2 if self.height() <= 128 else 6)
        if not self.ai:
            self.credit.move(self.width() - 105, self.height() - 24)

    def paintEvent(self, event):
        p = painter(self)
        self.panel(p)
        w, h, c = self.width(), self.height(), self.c
        if h <= 100:
            tr = self.ctrl.room.tr_text
            data = (c.prediction or {}) if self.ai else c.source_row
            title = tr("AI Forecast","Dự báo AI") + " · LSTM +1h" if self.ai else c.city[0] + " · " + ThemeManager.translate(condition(data))
            icon(p,"kit/ai" if self.ai else "cloud",30,h/2,30,BLUE)
            label(p,QRectF(55,6,219,23),title,14,WHITE,True)
            label(p,QRectF(54,28,119,h-32),fmt(data.get("Temperature"),"°C"),25,WHITE,True)
            icon(p,"drop",179,h*.63,16,MINT)
            label(p,QRectF(192,28,91,h-32),fmt(data.get("Humidity"),"%",0),20,MINT,True)
            note = ThemeManager.translate(timeline(c)) if self.ai else tr("Wind ","Gió ") + fmt(data.get("WindSpeed")," km/h") + " · " + ThemeManager.translate(c.api_state)
            label(p,QRectF(280,12,w-340,23),note,12,SOFT,True)
            when = stamp(c.weather.get("updated") or data.get("Timestamp"),"%H:%M")
            label(p,QRectF(280,37,w-380,22),tr("Updated ","Cập nhật ")+when if not self.ai else ThemeManager.translate(c.source_label),11,SOFT)
            p.end()
            return
        short = h <= 128
        compact = w < 496 and not short
        x = 14 if compact else 20
        mid = h * .50
        if self.ai:
            icon(p, "kit/ai", x + 10, 25, 21, BLUE)
            label(p, QRectF(x+27, 11, w-99, 28), "AI Forecast  ·  LSTM  +1 h", 14, WHITE, True)
            if c.prediction:
                temp, rh = c.prediction["Temperature"], c.prediction["Humidity"]
                px = 26 if short or w < 350 else 32 if compact else 36
                split = w * .49
                label(p, QRectF(x, mid-24, split-x, 48), fmt(temp,"°C"), px, WHITE, True, spacing=-.9)
                icon(p, "drop", split+7, mid+1, 19, MINT)
                label(p, QRectF(split+23, mid-24, w-split-29, 48), fmt(rh,"%"), px-3, MINT, True)
            else:
                label(p, QRectF(x, mid-20, w-2*x, 40),
                      "Loading forecast…" if c.busy else "Prediction unavailable", 18, WHITE, True)
            note = timeline(c)
            if c.prediction:
                note += "   ICT"
            label(p, QRectF(x, h-34,w-2*x,25), note, 12, SOFT)
        else:
            row = c.source_row
            code = row.get("WeatherCode")
            kind = group(code)
            night = c.weather.get("sky", {}).get("is_day") == 0
            state = c.api_state
            if state == "Online" and c.source_label == "Cached weather":
                state = "Cached"
            if c.tasks.name == "Opening data" or state == "Connecting":
                state = "Loading"
            if state == "Offline" and c.detail:
                state = "API error" if c.api_error else "Offline"
            if not c.weather and c.latest and not c.detail and not c.busy:
                state = "History"
            tint = {"Offline": WARN, "API error": ERROR, "Online": MINT, "Cached": WARN}.get(state, BLUE)
            icon(p, "pin", x+7, 26, 17, BLUE)
            label(p, QRectF(x+21,11,w-x-155,30), c.city[0], 13 if w < 355 else 15, WHITE, True)
            badge = QRectF(w-132, 13, 72, 25)
            box(p, badge, 12, color(tint,.12))
            label(p, badge, "API Online" if state == "Online" else state, 11, tint, True, Qt.AlignCenter)
            if kind == "storm":
                art = "kit/storm"
            elif kind == "rain":
                art = "rain"
            elif code in (71, 73, 75, 77, 85, 86):
                art = "snow"
            elif code == 0:
                art = "moon" if night else "sun"
            elif code in (1, 2) and not night:
                art = "sky"
            else:
                art = "overcast"
            sy = mid if short else mid-3
            if code in (45, 48):
                art = "fog"
            if row and code is not None and kind != "unknown":
                p.save()
                clip = QPainterPath()
                clip.addRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 17, 17)
                p.setClipPath(clip)
                glow(p, x+45, sy, w*.41, "#ffbe65" if art == "sun" else BLUE, .15)
                p.restore()
                icon(p, art, x+(23 if compact else 32), sy, 48 if compact or short else 67,
                     "#FFDA84" if kind == "storm" else None)
            left = x + ((59 if compact or short else 76) if row and kind != "unknown" else 0)
            k = w-(87 if compact else 105)
            label(p, QRectF(left,sy-24,k-left-4,48), fmt(row.get("Temperature"),"°C"),
                  27 if w < 350 else 30 if w < 496 else 35, WHITE, True, spacing=-1)
            icon(p, "drop", k+5, sy-7, 17, BLUE)
            label(p, QRectF(k+17,sy-21,w-k-18,28), fmt(row.get("Humidity"),"%",0),
                  17 if compact else 20, BLUE, True)
            label(p, QRectF(k-2,sy+4,w-k,18), "Humidity", 11, SOFT)
            weather = condition(row) if row else ("Updating…" if c.busy else "No weather data")
            wind = "Wind " + fmt(row.get("WindSpeed")," km/h")
            if not compact:
                start = x + (174 if w < 496 else 210)
                label(p, QRectF(start,sy-24,k-start-5,25), weather, 14, WHITE, True)
                label(p, QRectF(start,sy+1,k-start-5,22), wind, 12, SOFT)
            else:
                label(p, QRectF(x,h-47,w-x-6,18), weather + "   ·   " + wind, 11, SOFT)
            clock = stamp(row.get("Timestamp"), "%H:%M" if compact else "%d %b  %H:%M")
            name = "Current weather" if c.weather else "Historical" if row else "Outdoor"
            if c.source_label == "Cached weather":
                name = "Cached outdoor"
            note = name + "  ·  " + clock + " ICT"
            if c.weather.get("updated") and (not compact or c.source_label == "Cached weather"):
                updated = stamp(c.weather["updated"], "%d %b %H:%M" if compact else "%H:%M")
                note = "Cached  ·  Updated " + updated + " ICT" if compact else note + "   /   Updated " + updated
            label(p, QRectF(x,h-28,w-x-106,22), note, 11 if compact else 12, SOFT)
        p.end()


class TrendRange(QComboBox):
    def __init__(self):
        super().__init__()
        self.addItems(["24 hours", "72 hours", "7 days", "30 days", "API +48 h", "LSTM +1 h"])
        self.setStyleSheet("QComboBox::drop-down { border:none; width:21px; background:transparent; }")

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        icon(p, "right", self.width()-14, self.height()/2, 14, SOFT, 90)
        p.end()


class Trends(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.c = ctrl.climate
        self.phone = phone
        col = layout(QVBoxLayout, self, 4)
        row = layout(QHBoxLayout, gap=8)
        col.addLayout(row)
        self.choice = selector(["Temperature", "Humidity"])
        if phone:
            row.addWidget(self.choice, 1)
        else:
            row.addWidget(caption("Weather trends", 15), 1)
            row.setContentsMargins(0, 0, 0, 0)
        self.range = TrendRange()
        if phone:
            self.range.setFixedHeight(44)
            self.choice.setFixedHeight(44)
            self.range.setMinimumWidth(85)
            self.choice.setMinimumWidth(120)
        if not phone:
            self.range.setMinimumWidth(112)
        row.addWidget(self.range)
        self.charts = [
            Chart(ctrl, "Temperature  ·  °C", "#49EBFF"),
            Chart(ctrl, "Humidity  ·  %", "#CF96FF"),
        ]
        if phone:
            stack = QStackedWidget()
            stack.setFixedHeight(215)
            col.addWidget(stack)
            for chart in self.charts:
                stack.addWidget(chart)
            self.choice.currentIndexChanged.connect(stack.setCurrentIndex)
        else:
            for chart in self.charts:
                col.addWidget(chart, 1)
        if not phone:
            for chart in self.charts:
                chart.period.hide()
                chart.layout().setContentsMargins(8,4,8,3)
        self.range.currentIndexChanged.connect(self.refresh)
        self.c.changed.connect(self.refresh)
        self.c.status.connect(self.refresh_source)

    def refresh_source(self):
        if self.range.currentIndex() == 4:
            self.refresh()

    def refresh(self):
        index = self.range.currentIndex()
        if index != 4:
            self._forecast = None
            source = self.c.prediction if index==5 else self.c.frame
            if getattr(self,"_last_range",None)==index and self._last_data is source:
                return
            self._last_data = source
        self._last_range = index
        if self.range.currentIndex() == 5:
            pred = self.c.prediction
            for chart,key in zip(self.charts,("Temperature","Humidity")):
                if pred and pred.get(key) is not None:
                    frame = self.c.frame
                    times,values = [],[]
                    if not frame.empty and pred.get("input_time"):
                        from core.sky import local_time
                        end = local_time(pred["input_time"])
                        if end:
                            past = frame[frame.Timestamp<=end].tail(12)
                            times,values = past.Timestamp.tolist(),past[key].tolist()
                    chart.draw(times+[pred["target_time"]],values+[pred[key]],source="LSTM +1h")
                    chart.legend.set_items("LSTM "+fmt(pred[key],"°C" if key=="Temperature" else "%"))
                else:
                    chart.draw([],[])
            return
        if self.range.currentIndex() == 4:
            rows = self.c.weather.get("forecast", [])
            source = "API forecast" if self.c.source_label == "Current weather" else "Cached API"
            if getattr(self, "_forecast", None) is rows and getattr(self, "_source", None) == source:
                return
            self._forecast, self._source = rows, source
            for chart, key in zip(self.charts, ["Temperature", "Humidity"]):
                chart.draw([r["Timestamp"] for r in rows],
                           [r[key] if r.get(key) is not None else float("nan") for r in rows],
                           source=source)
            return
        self._forecast = None
        df = self.c.frame
        if df.empty:
            for chart in self.charts:
                chart.draw([], [])
            return
        hours = [24, 72, 168, 720][self.range.currentIndex()]
        df = df[(df.Timestamp.iloc[-1] - df.Timestamp).dt.total_seconds() < hours * 3600]
        for chart, key in zip(self.charts, ["Temperature", "Humidity"]):
            chart.draw(df.Timestamp.tolist(), df[key].to_numpy(dtype=float))
            value = self.c.source_row.get(key)
            if value is not None:
                chart.legend.set_items(fmt(value, " °C" if key == "Temperature" else " %"))


class ActivityStrip(Recent):
    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.setFixedHeight(80)

    def resizeEvent(self, event):
        self.open.move(self.width() - 115, 4)

    def paintEvent(self, event):
        p = painter(self)
        self.panel(p)
        w = self.width()
        label(p, QRectF(13, 0, 157, self.height()), "Recent activity", 15, WHITE, True)
        if not self.entries:
            label(p, QRectF(177, 0, w-290, self.height()), "No activity yet. Toggle a device to start.", 13, SOFT)
        n = min(4, max(1, w // 228))
        step = (w - 285) / n
        for i, entry in enumerate(self.entries[:n]):
            rect = QRectF(167 + step*i, 4, step - 5, self.height()-8)
            box(p, rect, 10, color(WHITE, .06), color(WHITE, .14))
            draw_entry(p, self.ctrl, entry, rect.adjusted(5, 0, -6, 0), False)
        p.end()


class Dashboard(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.phone = phone
        self.room = RoomPanel(ctrl, phone)
        self.grid = DeviceGrid(ctrl, phone)
        self.actions = Actions(ctrl)
        self.weather = Summary(ctrl)
        self.ai = Summary(ctrl, True)
        self.trends = Trends(ctrl, phone)
        self.count = caption("", 17 if phone else 16)
        ctrl.manager.countsChanged.connect(self.counts)
        self.counts(*ctrl.manager.counts)
        if phone:
            col = layout(QVBoxLayout, self, 9, (2, 5, 2, 12))
            self.room.setFixedHeight(318)
            from ui.assistant import Chat
            self.chat = Chat(ctrl,phone)
            self.chat.setFixedHeight(290)
            self.grid.setFixedHeight(162)
            self.grid.layout().setSpacing(4)
            self.weather.setFixedHeight(146)
            self.ai.setFixedHeight(135)
            self.trends.setFixedHeight(270)
            self.engine = ctrl.automation
            self.mode = Button(ctrl,"Manual","kit/automation","link",37)
            self.mode.clicked.connect(lambda:ctrl.navigate(7))
            self.engine.changed.connect(self.sync_mode)
            self.sync_mode()
            for widget in (self.room,self.grid,self.actions,self.trends,self.chat,self.weather,self.ai,self.mode):
                col.addWidget(widget)
        else:
            self.col = layout(QVBoxLayout, self, GAP, (2, 2, 2, 4))
            top = layout(QHBoxLayout, gap=GAP)
            from ui.assistant import Chat
            top.addWidget(self.weather, 1)
            top.addWidget(self.ai, 1)
            self.col.addLayout(top)
            main = layout(QHBoxLayout, gap=GAP)
            self.col.addLayout(main, 1)
            left = layout(QVBoxLayout, gap=5)
            right = layout(QVBoxLayout, gap=5)
            main.addLayout(left, 60)
            main.addLayout(right, 40)
            self.room.layout().itemAt(0).layout().addWidget(self.actions)
            self.actions.setFixedWidth(210)
            self.grid.layout().setSpacing(5)
            for i,card in enumerate(self.grid.cards.values()):
                self.grid.layout().removeWidget(card)
                self.grid.layout().addWidget(card,0,i)
                self.grid.layout().setColumnStretch(i,1)
            self.grid.layout().setRowStretch(1,0)
            left.addWidget(self.room,1)
            left.addWidget(self.grid)
            self.chat = Chat(ctrl,phone)
            right.addWidget(self.trends,54)
            right.addWidget(self.chat,46)
            self.recent = ActivityStrip(ctrl)
            self.recent.open.setFixedWidth(117)
            self.recent.setParent(self)
            self.recent.hide()
            self.room.switch.clicked.connect(lambda: self.room.setVisible(not self.room.isVisible()))

        scene = Button(ctrl,"Scenes","" if phone else "kit/home","glass",31)
        scene.setFixedWidth(82 if phone else 116)
        scene.clicked.connect(lambda:ctrl.navigate(9))
        self.room.header.addWidget(scene)
        self.trends.refresh()

    def sync_mode(self):
        index = self.engine.mode
        self.mode.setText(("Manual", "Suggest", "Auto")[index])
        self.mode.setAccessibleName(self.engine.modes[index])
        self.mode.setToolTip(self.engine.modes[index])

    def counts(self, total, active):
        self.count.setText(
            f"Devices   {active}/{total} active"
            if self.phone
            else f"Devices  ·  {active}/{total} on"
        )
        self.count.setToolTip(f"{total - active} inactive")

    def compact_desktop(self, height):
        self.col.setSpacing(5)
        self.grid.setFixedHeight(max(66,min(98,height//11)))
        self.recent.setFixedHeight(45)
        for item in (self.actions,self.actions.on,self.actions.off,self.trends.range):
            item.setFixedHeight(31)
        for chart in self.trends.charts:
            chart.setMinimumHeight(96)
        for card in (self.weather,self.ai):
            card.setFixedHeight(max(74,min(98,height//10)))
