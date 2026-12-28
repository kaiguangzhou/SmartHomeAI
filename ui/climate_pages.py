"""Views subscribe to the same Climate instance on desktop and phone."""

from datetime import datetime, timedelta

from PyQt5.QtCore import QDate, Qt, QTimer
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QHeaderView,
    QProgressBar,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.climate import CITIES, INTERVALS, ROOT, VN, stamp, report_r2
from ui.dashboard import Summary, Trends, condition, fmt, selector
from ui.panels import caption, layout, page_header
from widgets.theme import ThemeManager, PAD, TOUCH, ERROR
from widgets.buttons import Button
from widgets.chart_widget import Chart
from widgets.drawing import BLUE, MINT, SOFT, font
from widgets.glass_card import GlassCard


def section(ctrl, parent, phone, gap=12):
    card = GlassCard(ctrl)
    x = 14 if phone else PAD
    col = layout(QVBoxLayout, card, gap, (x, 16, x, 16))
    parent.addWidget(card)
    return col


def line(size=13, tint=SOFT):
    t = caption("", size, False, tint)
    t.setWordWrap(True)
    t.setMinimumHeight(size + 7)
    return t


def row_or_col(parent, phone):
    row = layout(QVBoxLayout if phone else QHBoxLayout, gap=14)
    parent.addLayout(row)
    return row


def action(ctrl, text, callback, main=False, icon=""):
    b = Button(ctrl, text, icon, "main" if main else "glass", TOUCH)
    b.clicked.connect(lambda: callback())
    b.setToolTip(text)
    return b


class Status(QWidget):
    def __init__(self, c, phone):
        super().__init__()
        self.c = c
        col = layout(QVBoxLayout, self, 6)
        self.message = line(12)
        self.message.setMinimumHeight(36 if phone else 24)
        col.addWidget(self.message)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        col.addWidget(self.bar)
        c.status.connect(self.update_message)
        self.update_message()

    def update_message(self):
        c = self.c
        tint = ERROR if c.failed else BLUE if c.busy else SOFT
        self.message.setProperty("tone", tint)
        self.message.setStyleSheet("color:" + ThemeManager.resolve(tint))
        self.bar.setVisible(c.busy)
        self.message.setText(c.message or "Ready")
        self.message.setToolTip(c.message)
        self.bar.setRange(0, 0 if c.busy and not c.percent else 100)
        self.bar.setValue(max(0, min(int(c.percent), 100)))


class Table(QTableWidget):
    def __init__(self, cols, phone, height=258):
        super().__init__(0, len(cols))
        self.setHorizontalHeaderLabels(cols)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setFont(font(12))
        self.verticalHeader().hide()
        h = self.horizontalHeader()
        h.setMinimumSectionSize(84)
        h.setSectionResizeMode(QHeaderView.Stretch)
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        self.setColumnWidth(0, 132)
        self.setFixedHeight(height)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def fill(self, rows):
        self.setRowCount(len(rows))
        for i, values in enumerate(rows):
            for j, v in enumerate(values):
                item = QTableWidgetItem(v)
                item.setTextAlignment(Qt.AlignCenter)
                self.setItem(i, j, item)
        self.scrollToTop()


class Weather(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.c = c = ctrl.climate
        col = layout(QVBoxLayout, self, 12, (5, 6, 5, 9))
        col.addWidget(page_header("Weather", "Open-Meteo   /   Outdoor observations and hourly forecasts   ·   UTC+7"))
        top = row_or_col(col, phone)
        self.summary = Summary(ctrl)
        self.summary.setFixedHeight(158)
        top.addWidget(self.summary, 6)
        form = section(ctrl, top, phone, 9)
        top.setStretch(1, 5)
        self.info = caption("Outdoor weather", 16)
        form.addWidget(self.info)
        grid = layout(QGridLayout, gap=8)
        form.addLayout(grid)
        self.fields = {}
        for i, key in enumerate(
            ["Pressure", "WindSpeed", "Rain", "CloudCover", "RainProbability", "Humidity"]
        ):
            self.fields[key] = item = caption("", 12, False, SOFT)
            grid.addWidget(item, i // 2, i % 2)
        self.details = line(12)
        form.addWidget(self.details)
        form = section(ctrl, col, phone)
        self.title = caption("API Forecast  ·  48 hours", 17)
        form.addWidget(self.title)
        self.note = line(12)
        form.addWidget(self.note)
        self.table = Table(
            [
                "Time  ·  UTC+7",
                "Temp °C",
                "RH %",
                "Rain %",
                "Rain mm",
                "Wind km/h",
                "Cloud %",
                "hPa",
            ],
            phone,
            213,
        )
        form.addWidget(self.table)
        self.trends = Trends(ctrl, phone)
        if not phone:
            self.trends.setFixedHeight(394)
        col.addWidget(self.trends)
        col.addStretch()
        self.pref = ctrl.room
        ctrl.room.changed.connect(self.translate)
        c.changed.connect(self.sync)
        c.status.connect(self.sync_state)
        self.sync()

    def sync_state(self):
        c = self.c
        tr = self.pref.tr_text
        updated = stamp(c.weather.get("updated"))
        self.details.setText(
            tr("Updated  ", "Cập nhật  ") + updated + "   ·   UTC+7"
            if not c.detail else tr("Offline  ·  ", "Ngoại tuyến  ·  ") + c.detail
        )
        self.details.setToolTip(c.detail)
        hours = len(c.weather.get("forecast", []))
        title = tr("API forecast", "Dự báo API")
        self.title.setText(title + (f"   ·   {hours} " + tr("hours", "giờ") if hours else ""))
        self.note.setText(
            (tr("Cached  ·  ", "Đã lưu  ·  ") if c.source_label != "Current weather" else "")
            + tr("Open-Meteo hourly forecast. Rain % is probability.",
                 "Dự báo theo giờ từ Open-Meteo. % mưa là xác suất mưa.")
            if hours else tr("No forecast available. Use the refresh button to request data.",
                             "Chưa có dự báo. Bấm Làm mới để lấy dữ liệu.")
        )

    def translate(self):
        r, tr = self.c.source_row, self.pref.tr_text
        self.info.setText(tr("Outdoor   /   ", "Ngoài trời   /   ") + ThemeManager.translate(condition(r)))
        for key, en, vi, unit in (
            ("Pressure", "Pressure", "Áp suất", " hPa"),
            ("WindSpeed", "Wind", "Gió", " km/h"),
            ("Rain", "Rain", "Mưa", " mm"),
            ("CloudCover", "Cloud", "Mây", "%"),
            ("RainProbability", "Rain chance", "Xác suất mưa", "%"),
            ("Humidity", "Humidity", "Độ ẩm", "%"),
        ):
            self.fields[key].setText(tr(en, vi) + "   " + fmt(r.get(key), unit, 0 if unit == "%" else 1))
        self.sync_state()

    def sync(self):
        c = self.c
        self.translate()
        rows = [
            [stamp(v["Timestamp"], "%d/%m/%y %H:%M")]
            + [
                fmt(v.get(k))
                for k in (
                    "Temperature",
                    "Humidity",
                    "RainProbability",
                    "Rain",
                    "WindSpeed",
                    "CloudCover",
                    "Pressure",
                )
            ]
            for v in c.weather.get("forecast", [])
        ]
        self.table.fill(rows)


class WeatherSettings(GlassCard):
    def __init__(self, ctrl, phone):
        super().__init__(ctrl)
        c = ctrl.climate
        col = layout(QVBoxLayout, self, 12, (17, 16, 17, 18))
        col.addWidget(caption("Weather location & refresh", 16))
        row = row_or_col(col, phone)
        self.city = selector([v[0] for v in CITIES])
        self.interval = selector(
            [
                "Manual refresh",
                "Every 10 minutes",
                "Every 15 minutes",
                "Every 30 minutes",
                "Every hour",
                "Every 3 hours",
            ]
        )
        self.interval.setProperty("translateItems", [self.interval.itemText(i) for i in range(self.interval.count())])
        self.city.setFixedHeight(TOUCH)
        self.interval.setFixedHeight(TOUCH)
        values = INTERVALS
        self.apply = action(
            ctrl,
            "Apply settings",
            lambda: c.configure(
                CITIES[self.city.currentIndex()], values[self.interval.currentIndex()]
            ),
            True,
        )
        for w in [self.city, self.interval, self.apply]:
            row.addWidget(w, 0 if phone else 1)
        self.info = line(12)
        col.addWidget(self.info)

        def sync():
            self.city.setCurrentIndex(CITIES.index(c.city))
            self.interval.setCurrentIndex(values.index(c.interval))
            self.info.setText(
                f"{c.city[0]}    {c.city[1]}° N   {c.city[2]}° E\n" +
                ctrl.room.tr_text("Each location uses its own data and model.",
                                  "Mỗi vị trí dùng dữ liệu và mô hình riêng.")
            )

        c.locationChanged.connect(sync)
        ctrl.room.changed.connect(sync)
        c.status.connect(lambda: self.apply.setEnabled(not c.busy))
        sync()


class Dataset(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.c = c = ctrl.climate
        col = layout(QVBoxLayout, self, 12, (5, 6, 5, 9))
        form = section(ctrl, col, phone)
        self.title = caption("", 17)
        form.addWidget(self.title)
        col.insertWidget(0, page_header("Data Management", "SQLite   /   Hourly records for the selected location. Import and export CSV in UTC."))
        self.summary = line()
        form.addWidget(self.summary)
        form.addWidget(caption("Open-Meteo  ·  Historical Weather API", 14, True, BLUE))
        dates = layout(QVBoxLayout if phone else QHBoxLayout, gap=10)
        form.addLayout(dates)
        self.start, self.end = QDateEdit(), QDateEdit()
        for edit, name, delta in [
            (self.start, "Start date · UTC", -371),
            (self.end, "End date · UTC", -7),
        ]:
            block = layout(QVBoxLayout, gap=5)
            block.addWidget(caption(name, 12, False, SOFT))
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd")
            edit.setDate(QDate.currentDate().addDays(delta))
            edit.setFixedHeight(TOUCH if phone else 36)
            block.addWidget(edit)
            dates.addLayout(block)
        self.buttons = {}
        grid = layout(QGridLayout, gap=9)
        form.addLayout(grid)
        n = 2 if phone else 4
        for i, (name, callback) in enumerate(
            [
                ("Collect Data", self.collect),
                ("Stop", c.tasks.stop),
                ("Import Dataset", self.load),
                ("Export CSV", self.save),
            ]
        ):
            self.buttons[name] = b = action(ctrl, name, callback, i == 0)
            grid.addWidget(b, i // n, i % n)
        form.addWidget(Status(c, phone))
        form = section(ctrl, col, phone)
        self.quality = line(13, MINT)
        self.stats = line(12)
        quality_head = layout(QHBoxLayout, gap=6)
        quality_head.addWidget(caption("Data quality", 15), 1)
        self.fill = action(ctrl, "Fill largest gap", self.fill_gap)
        self.fill.setFixedSize(132, TOUCH if phone else 36)
        quality_head.addWidget(self.fill)
        form.addLayout(quality_head)
        form.addWidget(self.quality)
        form.addWidget(self.stats)
        form.addWidget(caption("Stored records  ·  UTC+7", 15))
        filters = row_or_col(form, phone)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Date · YYYY, YYYY-MM or YYYY-MM-DD")
        self.search.setToolTip("Use a date in UTC+7, for example 2025-02-28")
        self.search.setAccessibleName("Find records by local date in UTC+7")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(TOUCH)
        self.period = selector(["All records", "Latest 24 hours", "Latest 7 days", "Latest 30 days"])
        self.period.setProperty("translateItems", ["All records", "Latest 24 hours", "Latest 7 days", "Latest 30 days"])
        self.period.setFixedHeight(TOUCH)
        filters.addWidget(self.search)
        filters.addWidget(self.period)
        self.page = 0
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(200)
        self.delay.timeout.connect(self.reset_page)
        self.search.textChanged.connect(lambda: self.delay.start())
        self.search.returnPressed.connect(self.reset_page)
        self.period.currentIndexChanged.connect(self.reset_page)
        c.locationChanged.connect(self.reset_location)
        self.page_info = line(12, BLUE)
        form.addWidget(self.page_info)
        self.table = Table(
            ["Time  ·  UTC+7", "Temp °C", "RH %", "hPa", "Wind km/h", "Rain mm", "Cloud %"], phone
        )
        form.addWidget(self.table)
        paging = layout(QHBoxLayout, gap=8)
        self.previous = action(ctrl, "Newer", lambda: self.move_page(-1))
        self.next_page = action(ctrl, "Older", lambda: self.move_page(1))
        paging.addWidget(self.previous)
        paging.addWidget(self.next_page)
        form.addLayout(paging)
        note = line(12)
        note.setText("Filters affect this table only. Export CSV includes the full city history in UTC.")
        form.addWidget(note)
        self._city = c.city
        col.addStretch()
        c.changed.connect(self.sync)
        c.status.connect(self.enable)
        self.sync()

    def reset_location(self):
        if getattr(self, "_city", None) != self.c.city:
            self._city = self.c.city
            self.search.clear()
            self.period.setCurrentIndex(0)
            self.reset_page()

    def reset_page(self):
        self.delay.stop()
        self.page = 0
        self.show_page()

    def move_page(self, delta):
        self.page += delta
        self.show_page()

    def show_page(self):
        # The controller already holds the selected city's data in UTC order.
        # Binary searches avoid converting the full history into strings in the GUI.
        df = self.c.frame
        start, stop = 0, len(df)
        if stop:
            times = df.Timestamp
            days = (0, 1, 7, 30)[self.period.currentIndex()]
            if days:
                start = int(times.searchsorted(times.iloc[-1] - timedelta(days=days), side="right"))
        query = self.search.text().strip()
        error = ""
        if query and stop:
            try:
                pattern = {4: "%Y", 7: "%Y-%m", 10: "%Y-%m-%d"}[len(query)]
                first = datetime.strptime(query, pattern).replace(tzinfo=VN)
                if first.strftime(pattern) != query:
                    raise ValueError
                if len(query) == 4:
                    end = first.replace(year=first.year + 1)
                elif len(query) == 7:
                    end = (first + timedelta(days=32)).replace(day=1)
                else:
                    end = first + timedelta(days=1)
                start = max(start, int(times.searchsorted(first)))
                stop = int(times.searchsorted(end))
            except (ValueError, KeyError, OverflowError):
                error = "Enter a valid date as YYYY, YYYY-MM or YYYY-MM-DD."
                stop = 0
        count = max(0, stop - start)
        pages = (count + 99) // 100
        self.page = max(0, min(self.page, pages - 1))
        self.previous.setEnabled(self.page > 0)
        self.next_page.setEnabled(self.page + 1 < pages)
        self.table.setVisible(bool(count))
        if not count:
            self.page_info.setText(error or ("No stored records." if df.empty else "No matching records."))
            self.table.fill([])
            return
        high = stop - self.page * 100
        rows = df.iloc[max(start, high - 100):high].iloc[::-1]
        self.page_info.setText(f"{count:,} records    ·    Page {self.page + 1} of {pages}")
        self.table.fill([
            [stamp(r[0], "%d/%m/%y %H:%M")] + [fmt(v) if v == v else "—" for v in r[1:]]
            for r in rows.itertuples(index=False, name=None)
        ])

    def fill_gap(self):
        dates = self.c.largest_gap()
        if dates:
            self.start.setDate(QDate.fromString(dates[0], Qt.ISODate))
            self.end.setDate(QDate.fromString(dates[1], Qt.ISODate))
            self.collect()

    def collect(self):
        self.c.dataset(
            "Collect Data",
            self.start.date().toString(Qt.ISODate),
            self.end.date().toString(Qt.ISODate),
        )

    def load(self):
        path = QFileDialog.getOpenFileName(
            self, "Import into " + self.c.city[0], str(ROOT / "data"), "CSV (*.csv)"
        )[0]
        if path:
            self.c.dataset("Import CSV", path)

    def save(self):
        path = QFileDialog.getSaveFileName(
            self, "Export hourly data", "weather.csv", "CSV (*.csv)"
        )[0]
        if path:
            self.c.dataset("Export CSV", path)

    def enable(self):
        c = self.c
        self.fill.setEnabled(bool(c.gaps) and not c.busy)
        for key, b in self.buttons.items():
            b.setEnabled(
                c.tasks.name == "Collect Data"
                if key == "Stop"
                else not c.busy and (key != "Export CSV" or not c.frame.empty)
            )

    def sync(self):
        c = self.c
        df = c.frame
        self.title.setText(f"{c.city[0]}  ·  {len(df):,} rows")
        s = (
            "No stored hours"
            if df.empty
            else stamp(df.Timestamp.iloc[0]) + "   →   " + stamp(df.Timestamp.iloc[-1]) + "   UTC+7"
        )
        self.summary.setText(s)
        gap = c.largest_gap()
        self.fill.setToolTip("Download archive " + " to ".join(gap) if gap else "No gaps")
        self.quality.setText(f"{c.missing:,} incomplete rows    ·    {c.gaps:,} missing hours")
        self.stats.setText(
            ("Last import  ·  " + str(c.last_stats["source"]) + "\n" if c.last_stats else "")
            + "Hourly samples only. Gaps are excluded from LSTM windows. Import CSV for this city only."
        )
        # Exports and model updates reuse the frame. Keep table scroll and selection.
        if getattr(self, "_displayed_frame", None) is not df:
            self._displayed_frame = df
            self.show_page()
        self.enable()


class Forecast(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.c = c = ctrl.climate
        self.ctrl = ctrl
        col = layout(QVBoxLayout, self, 12, (5, 6, 5, 9))
        top = row_or_col(col, phone)
        col.insertWidget(0, page_header("AI Forecast", "LSTM   /   Outdoor temperature and humidity one hour after the latest complete input."))
        self.pred = Summary(ctrl, True)
        self.pred.open.hide()
        self.pred.setFixedHeight(134)
        top.addWidget(self.pred, 4)
        title = section(ctrl, top, phone, 8)
        top.setStretch(1, 6)
        self.model = caption("", 16, True, MINT)
        self.details = line()
        self.loss = line(12, BLUE)
        for t in [self.model, self.details, self.loss]:
            title.addWidget(t)
        form = section(ctrl, col, phone)
        row = layout(QHBoxLayout, gap=12)
        form.addLayout(row)
        row.addWidget(caption("Training  ·  Max epochs", 15), 1)
        self.epochs = QSpinBox()
        self.epochs.setRange(1, 1000)
        self.epochs.setValue(20)
        self.epochs.setFixedSize(89, 35)
        row.addWidget(self.epochs)
        grid = layout(QGridLayout, gap=9)
        form.addLayout(grid)
        n = 2 if phone else 6
        self.buttons = {}
        for i, key in enumerate(
            [
                "Train Model",
                "Stop Training",
                "Load Model",
                "Predict Weather",
                "Evaluate Model",
                "Export Results",
            ]
        ):
            self.buttons[key] = b = action(ctrl, key, lambda k=key: self.run_action(k), i in (0, 3))
            grid.addWidget(b, i // n, i % n)
        form.addWidget(Status(c, phone))
        mid = row_or_col(col, phone)
        metrics = section(ctrl, mid, phone, 8)
        metrics.addWidget(caption("Test error  ·  LSTM vs persistence", 15))
        self.metric = []
        grid = layout(QGridLayout, gap=8)
        metrics.addLayout(grid)
        for i, name in enumerate(
            [
                "Target",
                "MAE",
                "RMSE",
                "Base MAE",
                "Base RMSE",
                "°C",
                "",
                "",
                "",
                "",
                "RH pp",
                "",
                "",
                "",
                "",
            ]
        ):
            cel = caption(
                name,
                (9 if phone else 12) if i < 5 else (11 if phone else 14),
                i > 4,
                MINT if i % 5 in (1, 2) else SOFT,
            )
            grid.addWidget(cel, i // 5, i % 5)
            self.metric.append(cel)
        grid.setColumnStretch(0, 9)
        for k in range(1, 5):
            grid.setColumnStretch(k, 11 if k < 3 else 15)
        self.test = line(12)
        metrics.addWidget(self.test)
        self.loss_plot = Chart(ctrl, "Loss", "#ffbf84", True, True)
        self.loss_plot.setMinimumHeight(183)
        mid.addWidget(self.loss_plot)
        head = layout(QHBoxLayout, gap=6)
        head.addWidget(caption("Test predictions", 16), 1)
        self.range = selector(["24 hours", "72 hours", "7 days", "All test"])
        self.range.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.range.setMinimumContentsLength(9)
        self.range.setProperty("translateItems", ["24 hours", "72 hours", "7 days", "All test"])
        self.range.setCurrentIndex(1)
        head.addWidget(self.range)
        col.addLayout(head)
        bottom = row_or_col(col, phone)
        self.charts = [
            Chart(ctrl, "Temperature · °C", BLUE, True),
            Chart(ctrl, "Humidity · %", "#ACBFFF", True),
        ]
        for chart in self.charts:
            chart.setMinimumHeight(190)
            bottom.addWidget(chart)
        col.addStretch()
        c.training.connect(self.progress)
        c.changed.connect(self.sync)
        c.status.connect(self.enable)
        self.range.currentIndexChanged.connect(self.curves)
        self.sync()

    def run_action(self, key):
        if key == "Stop Training":
            return self.c.tasks.stop()
        path = None
        if key == "Load Model":
            path = QFileDialog.getExistingDirectory(self, key, str(ROOT / "models"))
            if not path:
                return
        if key == "Export Results":
            path = QFileDialog.getSaveFileName(self, key, "results.zip", "ZIP (*.zip)")[0]
            if not path:
                return
        self.c.ai(key, path, self.epochs.value())

    def enable(self):
        c = self.c
        self.epochs.setEnabled(not c.busy)
        for key, b in self.buttons.items():
            enabled = not c.busy
            if key == "Stop Training":
                enabled = c.tasks.name == "Train Model"
            elif key in ("Predict Weather", "Evaluate Model", "Export Results"):
                enabled &= c.folder is not None
            elif key == "Train Model":
                enabled &= not c.frame.empty
            b.setEnabled(enabled)
        if c.tasks.name == "Train Model":
            self.model.setText("Training   ·   CPU")

    def progress(self):
        h = self.c.history
        self.loss_plot.draw(
            [i["epoch"] for i in h], [i["loss"] for i in h], [i["val_loss"] for i in h]
        )
        self.loss.setText(
            "No loss history"
            if not h
            else "Epoch {epoch}    ·    Loss {loss:.5f}    ·    Val loss {val_loss:.5f}".format(
                **h[-1]
            )
        )

    def curves(self):
        r = self.c.report
        count = [24, 72, 168, None][self.range.currentIndex()]
        points = r["predictions"] if r else []
        if count:
            if points:
                end = datetime.fromisoformat(points[-1]["Timestamp"])
                cutoff = end - timedelta(hours=count)
                points = [p for p in points[-count:] if datetime.fromisoformat(p["Timestamp"]) > cutoff]
        for key, g in zip(["Temperature", "Humidity"], self.charts):
            g.draw(
                [p["Timestamp"] for p in points],
                [p[key] for p in points],
                [p["pred_" + key] for p in points],
            )

    def sync(self):
        c = self.c
        r = c.report
        ready = r and not c.model_error
        self.model.setText(("Model ready" if ready else "Model not ready") + "   ·   " + c.city[0])
        self.model.setToolTip(str(c.folder or ""))
        self.model.setProperty("tone", MINT if ready else SOFT)
        self.model.setStyleSheet("color:" + ThemeManager.resolve(self.model.property("tone")))
        desc = f"{len(c.frame):,} rows"
        if r:
            desc += f"   ·   {r['window']} h input   ·   Best epoch {r['best_epoch']}"
            trained = stamp(r["trained_at"]) + " ICT" if r.get("trained_at") else "Not recorded"
            desc += f"\nLSTM   /   {c.folder.name}   ·   +1 hour\nLast trained   {trained}"
        if c.prediction:
            desc += "\nInput ends  " + stamp(c.prediction["input_time"]) + "   UTC+7"
        if c.model_error:
            desc += "\n" + c.model_error
        if not r:
            desc += "\nLoad a model for this city or train on at least 72 hourly records."
        self.details.setText(desc)
        if r is getattr(self, "_shown_report", False):
            self.progress()
            self.enable()
            return
        self._shown_report = r
        for i, k in enumerate(["Temperature", "Humidity"]):
            for j, col in enumerate(["mae", "rmse", "baseline_mae", "baseline_rmse"]):
                self.metric[6 + 5 * i + j].setText(fmt(r["metrics"][k][col], "", 3) if r else "—")
        if r:
            rows = r["predictions"]
            scores = [report_r2(rows, key) for key in ("Temperature", "Humidity")]
            temp, rh = ["N/A" if score is None else f"{score:.3f}" for score in scores]
            period = " – ".join(stamp(row["Timestamp"], "%d %b %Y") for row in (rows[0], rows[-1]))
        self.test.setText(
            "No test results yet."
            if not r
            else f"{len(r['predictions']):,} test targets  ·  RH in percentage points.\nBaseline repeats the previous hour."
                 f"\n{period}\nR²   Temperature {temp}   ·   RH {rh}"
        )
        self.progress()
        self.curves()
        self.enable()
