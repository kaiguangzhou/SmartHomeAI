"""Navigation pages. The shells only decide placement and density."""

import sqlite3
from functools import partial

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QFontMetrics, QPixmap
from PyQt5.QtWidgets import (
    QDialog, QComboBox, QSpinBox, QCheckBox, QLabel,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QScroller,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.climate_pages import Dataset, Forecast, Weather, WeatherSettings
from ui.dashboard import Dashboard
from ui.room_panel import RoomSettings
from widgets.pixel_room import PixelRoom
from core.climate import age
from ui.panels import Actions, History, Overview, caption, layout, page_header
from widgets.theme import ThemeManager, PAD, GAP, MINT, BLUE
from widgets.drawing import ASSETS
from widgets.buttons import Button
from widgets.device_card import DevicePanel
from widgets.drawing import MUTED, SOFT, painter
from widgets.glass_card import GlassCard
from widgets.toggle_switch import ToggleSwitch


class Scrolling(QScrollArea):
    def __init__(self, content):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidget(content)
        self.setFrameShape(QScrollArea.NoFrame)
        content.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        QScroller.grabGesture(self.viewport(), QScroller.TouchGesture)
        self.animated = [item for item in content.findChildren(DevicePanel)
                         if item.device.icon in ("fan", "ac")]
        self.animated.extend(content.findChildren(PixelRoom))
        for item in self.animated:
            item.viewport = self.viewport()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        for item in getattr(self, "animated", ()):
            item.update_rotation()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for item in getattr(self, "animated", ()):
            item.update_rotation()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)


class DeviceRow(DevicePanel):
    def __init__(self, ctrl, device, phone):
        super().__init__(ctrl, device, phone, row=True)
        self.setFixedHeight(90 if phone else 99)
        row = layout(QHBoxLayout, self, 4, (53 if phone else 82, 8, 9 if phone else 22, 8))
        col = layout(QVBoxLayout, gap=6)
        row.addLayout(col, 1)
        self.title = caption("", 13 if phone else 18)
        self.status = caption("", 12, False, MUTED)
        col.addStretch()
        col.addWidget(self.title)
        col.addWidget(self.status)
        col.addStretch()
        row.addWidget(self.edit)
        if not phone:
            row.addSpacing(16)
        row.addWidget(self.toggle)
        ctrl.manager.changed.connect(self.sync_labels)
        self.sync_labels(device)

    def sync_labels(self, device):
        if self.device.id == device.id:
            self._update_name()
            self.title.setToolTip(device.name)
            self.status.setText(device.code + "  ·  " + device.status)

    def _update_name(self):
        metrics = QFontMetrics(self.title.font())
        width = max(1, self.title.width() - 2)
        self.title.setText(metrics.elidedText(self.device.name, Qt.ElideRight, width))

    def resizeEvent(self, event):
        self._update_name()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_name()

    def paintEvent(self, event):
        p = painter(self)
        self.panel(p, 0.6 * self.level)
        s = 34 if self.phone else 50
        x = 27 if self.phone else 42
        self.draw_equipment(p, x, self.height() / 2, s)
        p.end()


class Devices(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        col = layout(QVBoxLayout, self, 12, (5, 10, 5, 12))
        col.addWidget(page_header("Device Control", "Manage four simulated devices. A manual command stops Auto."))
        col.addWidget(Overview(ctrl, phone))
        self.rows = {}
        for d in ctrl.manager.devices.values():
            self.rows[d.id] = row = DeviceRow(ctrl, d, phone)
            col.addWidget(row)
        col.addWidget(Actions(ctrl))
        history = Button(ctrl, "Activity Log", "history")
        history.clicked.connect(lambda: ctrl.navigate(6))
        col.addWidget(history)
        col.addStretch()


class RenameDialog(QDialog):
    def __init__(self, ctrl, device_id, parent):
        super().__init__(parent)
        self.setWindowTitle("Rename device")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.ctrl, self.device_id = ctrl, device_id
        self.setFixedWidth(min(375, parent.width() - 18))
        col = layout(QVBoxLayout, self, 12, (20, 19, 20, 19))
        device = ctrl.manager.devices[device_id]
        col.addWidget(caption("Rename " + device.code, 19))
        self.field = QLineEdit(device.name)
        self.field.setAccessibleName("Device name")
        self.field.setMaxLength(32)
        self.field.selectAll()
        self.field.returnPressed.connect(self.save)
        col.addWidget(self.field)
        self.hint = caption("1–32 characters. Use a unique name.", 12, False, SOFT)
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.hint.setMinimumHeight(34)
        col.addWidget(self.hint)
        row = layout(QHBoxLayout, gap=10)
        col.addLayout(row)
        self.cancel = Button(ctrl, "Cancel")
        self.ok = Button(ctrl, "Save", "", "main")
        self.cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self.save)
        row.addWidget(self.cancel)
        row.addWidget(self.ok)

    def save(self):
        try:
            self.ctrl.manager.rename(self.device_id, self.field.text())
        except (ValueError, sqlite3.Error) as exc:
            self.hint.setText(str(exc))
            self.hint.setStyleSheet("color: #ffc9a3;")
            self.field.setFocus()
            return
        self.accept()


class Settings(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.ctrl = ctrl
        col = layout(QVBoxLayout, self, 14, (5, 10, 5, 15))
        col.addWidget(page_header("Settings", "Appearance, weather location and display preferences"))
        if phone:
            links = layout(QVBoxLayout, gap=8)
            col.addLayout(links)
            for index, title, icon in (
                (7, "Smart Automation", "kit/automation"),
                (8, "About Project", "kit/info"),
                (9, "Scenes", "kit/home"),
            ):
                link = Button(ctrl, title, icon, "glass", 44)
                link.clicked.connect(lambda _, i=index: ctrl.navigate(i))
                links.addWidget(link)
        appearance = GlassCard(ctrl)
        form = layout(QVBoxLayout, appearance, 9, (PAD,14,PAD,14))
        col.addWidget(appearance)
        form.addWidget(caption("Weather background", 15))
        self.theme = QComboBox()
        self.theme.addItems(["Auto", "Light", "Dark"])
        self.theme.setFixedHeight(44)
        self.theme.activated.connect(lambda index: self.set_theme(("Auto", "Light", "Dark")[index]))
        form.addWidget(self.theme)
        self.room = RoomSettings(ctrl)
        col.addWidget(self.room)
        self.weather = WeatherSettings(ctrl, phone)
        col.addWidget(self.weather)
        self.options = {}
        for key, name in [("motion", "Animations"), ("clock24", "24-hour clock"),("notifications","Notifications")]:
            panel = GlassCard(ctrl)
            panel.setFixedHeight(68)
            row = layout(QHBoxLayout, panel, 8, (19, 0, 14, 0))
            row.addWidget(caption(name, 15), 1)
            self.options[key] = option = ToggleSwitch(ctrl, name)
            option.clicked.connect(partial(ctrl.prefer, key))
            row.addWidget(option)
            col.addWidget(panel)
        card = GlassCard(ctrl)
        form = layout(QVBoxLayout, card, 10, (20, 18, 20, 20))
        form.addWidget(caption("Simulation mode", 16))
        text = caption(
            "Commands control virtual devices only. Names, activity and preferences "
            "are saved locally. Every new session starts with all devices off.",
            13,
            False,
            SOFT,
        )
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        text.setMinimumHeight(84 if phone else 38)
        form.addWidget(text)
        col.addWidget(card)
        self.mode = Button(
            ctrl,
            "Desktop Mode" if phone else "Mobile Mode",
            "monitor" if phone else "phone",
            "main",
        )
        self.mode.clicked.connect(lambda: ctrl.requestMode.emit(not phone))
        col.addWidget(self.mode)
        col.addStretch()
        col.addWidget(caption("Wi-Fi · LAN   /   Ctrl + M",14))
        reset = Button(ctrl,"Reset settings","refresh")
        reset.clicked.connect(self.reset_defaults)
        col.addWidget(reset)
        ctrl.preferencesChanged.connect(self.refresh)
        ctrl.room.changed.connect(self.refresh)
        self.refresh()

    def reset_defaults(self):
        tr = self.ctrl.room.tr_text
        answer = QMessageBox.question(
            self,
            tr("Reset settings", "Đặt lại cài đặt"),
            tr("Restore the default application settings?",
               "Khôi phục các cài đặt mặc định của ứng dụng?"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        from core.climate import CITIES
        from core.pixel_room import OPTIONS
        for k in self.options:
            self.ctrl.prefer(k,True)
        for k,items in OPTIONS.items():
            self.ctrl.room.save(k,items[0])
        self.set_theme("Auto")
        self.ctrl.climate.configure(CITIES[0],10)
        self.ctrl.automation.select(0)
        self.ctrl.automation.rain_rule = False
        self.ctrl.automation.rules = (28,32,False)
        self.ctrl.log.put_many({"fan_limit":28,"ac_limit":32,"night_light":0})
        self.ctrl.automation.changed.emit()
        self.ctrl.requestMode.emit(False)

    def set_theme(self, value):
        try:
            self.ctrl.log.put("theme", value)
            self.ctrl.theme = value
        except sqlite3.Error as exc:
            self.ctrl.manager.error.emit(str(exc))
        self.ctrl.preferencesChanged.emit()

    def refresh(self):
        titles = self.ctrl.room.tr_text(("Auto", "Light", "Dark"), ("Tự động", "Sáng", "Tối"))
        for index, title in enumerate(titles):
            self.theme.setItemText(index, title)
        self.theme.setCurrentIndex(("Auto", "Light", "Dark").index(self.ctrl.theme))
        for key, option in self.options.items():
            option.setChecked(getattr(self.ctrl, key))


class Rules(GlassCard):
    def __init__(self, ctrl, phone):
        super().__init__(ctrl)
        self.engine = a = ctrl.automation
        col = layout(QVBoxLayout, self, 12, (16, 18, 16, 18))
        col.addWidget(page_header("Smart Automation", "Outdoor simulation   /   Choose who controls the devices."))
        self.active = caption("", 15, True, MINT)
        col.addWidget(self.active)
        self.mode = QComboBox()
        self.mode.addItems(a.modes)
        self.mode.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.mode.setFixedHeight(44)
        self.mode.activated[int].connect(a.select)
        col.addWidget(self.mode)
        self.info = caption("", 14, False, SOFT)
        self.info.setWordWrap(True)
        col.addWidget(self.info)
        preview = GlassCard(ctrl)
        summary = layout(QVBoxLayout, preview, 8, (14,12,14,12))
        self.source = caption("", 12, True, BLUE)
        self.source.setWordWrap(True)
        summary.addWidget(self.source)
        self.preview = caption("", 14)
        self.preview.setWordWrap(True)
        summary.addWidget(self.preview)
        col.addWidget(preview)
        self.apply = Button(ctrl, "Apply suggestions", "spark", "main", 46)
        self.apply.clicked.connect(a.apply)
        actions = layout(QVBoxLayout if phone else QHBoxLayout, gap=8)
        col.addLayout(actions)
        actions.addWidget(self.apply)
        stop = Button(ctrl, "Return to Manual", "off", "glass", 44)
        stop.clicked.connect(lambda: a.select(0))
        actions.addWidget(stop)
        col.addWidget(caption("Cooling thresholds", 17))
        policy = caption("LSTM +1 h   ·   Fan below the AC threshold. Both release 1 °C below their start point. "
                         "Open-Meteo   ·   Rain or a storm closes the window. Night lighting is optional.",
                         13, False, SOFT)
        policy.setWordWrap(True)
        col.addWidget(policy)
        thresholds = layout(QVBoxLayout if phone else QHBoxLayout, gap=10)
        col.addLayout(thresholds)
        self.fan, self.ac = QSpinBox(), QSpinBox()
        for box, name in [(self.fan, "Fan"), (self.ac, "AC")]:
            box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            box.setRange(10, 50)
            box.setPrefix(name + " threshold   ")
            box.setSuffix(" °C")
            box.setFixedHeight(44)
            thresholds.addWidget(box)
        self.night = QCheckBox("Turn light on at night")
        self.night.setText(ctrl.room.tr_text("Turn light on at night","Bật đèn vào ban đêm"))
        ctrl.room.changed.connect(lambda: self.night.setText(ctrl.room.tr_text("Turn light on at night","Bật đèn vào ban đêm")))
        self.night.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.night.setMinimumHeight(44)
        col.addWidget(self.night)
        save = Button(ctrl, "Save rules", "settings", "glass", 44)
        save.clicked.connect(self.save)
        col.addWidget(save)
        col.addStretch()
        self.loaded = None
        self.preferences = ctrl.room
        ctrl.room.changed.connect(self.sync)
        a.changed.connect(self.sync)
        self.sync()

    def save(self):
        a = self.engine
        values = self.fan.value(), self.ac.value(), self.night.isChecked()
        if values[0] >= values[1]:
            self.preview.setText(self.ctrl.room.tr_text("Fan threshold must be below AC.",
                                                       "Ngưỡng quạt phải thấp hơn ngưỡng máy lạnh."))
            return
        try:
            a.manager.log.put_many(dict(zip(("fan_limit", "ac_limit", "night_light"), map(int, values))))
        except sqlite3.Error as exc:
            a.manager.error.emit(str(exc))
            return
        a.rules = values
        self.loaded = None
        a.changed.emit()

    def sync(self):
        a = self.engine
        tr = self.preferences.tr_text
        modes = tr(a.modes,("Thủ công","Gợi ý AI","Tự động"))
        for i,title in enumerate(modes):
            self.mode.setItemText(i,title)
        self.mode.setCurrentIndex(a.mode)
        self.active.setText("●   " + modes[a.mode] + tr(" active"," đang bật"))
        self.info.setText(tr((
            "Only your commands change device states.",
            "Review each suggestion, then apply it. Conditions are checked again when you confirm.",
            "Rules run after successful weather updates. Any manual device command stops Auto.",
        ),("Chỉ lệnh của bạn thay đổi trạng thái thiết bị.",
           "Xem gợi ý rồi áp dụng. Điều kiện được kiểm tra lại khi xác nhận.",
           "Quy tắc chạy sau mỗi lần cập nhật thời tiết thành công. Lệnh thủ công dừng chế độ tự động."))[a.mode])
        fan, ac, night = a.rules
        self.fan.setPrefix(tr("Fan threshold   ", "Ngưỡng quạt   "))
        self.ac.setPrefix(tr("AC threshold   ", "Ngưỡng máy lạnh   "))
        self.source.setText(f"{ThemeManager.translate(a.c.source_label)}   /   "
                            f"{tr('Fan', 'Quạt')} ≥ {fan} °C   ·   {tr('AC', 'Máy lạnh')} ≥ {ac} °C"
                            + (tr("   ·   Night light enabled", "   ·   Bật đèn ban đêm") if night else ""))
        if self.loaded != a.rules:
            self.loaded = a.rules
            self.fan.setValue(a.rules[0])
            self.ac.setValue(a.rules[1])
            self.night.setChecked(a.rules[2])
        plan = a.pending() if a.mode else []
        self.apply.setEnabled(a.mode == 1 and bool(plan))
        lines = []
        for i, on, reason in plan:
            state = "CLOSED" if i == 4 else "ON" if on else "OFF"
            if i in (1, 2):
                reason += f" · Fan {fan} °C / AC {ac} °C"
            lines.append(f"{ThemeManager.translate(a.manager.devices[i].name)} → "
                         f"{ThemeManager.translate(state)} · {ThemeManager.translate(reason)}")
        if not a.mode:
            message = tr("Automatic commands are off.", "Lệnh tự động đang tắt.")
        elif a.c.source_label != "Current weather":
            message = tr("Waiting for an outdoor observation less than 45 minutes old.",
                         "Đang chờ quan trắc ngoài trời mới trong 45 phút qua.")
        elif not a.c.prediction or a.c.model_error or age(a.c.prediction["target_time"]) >= 0:
            message = tr("Cooling paused. No live LSTM forecast.",
                         "Tạm dừng làm mát vì chưa có dự báo LSTM hợp lệ.")
        else:
            message = tr("No device changes needed.", "Không cần đổi trạng thái thiết bị.")
        if a.rain_rule:
            lines.append(tr("Rain rule enabled for this session.","Đang bật đóng cửa khi mưa trong phiên này."))
        self.preview.setText("\n".join(lines) or message)


class Pages(QStackedWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        from ui.simulation import SceneEditor,Lab
        self.ctrl,self.phone = ctrl,phone
        self.factories = (Dashboard,Devices,Weather,Forecast,Dataset,Settings,
                          lambda c,p: History(c),Rules,self.about_page,SceneEditor,Lab,
                          self.advanced_page)
        self.loaded = {}
        for _ in self.factories:
            self.addWidget(QWidget())
        self.open_page(0)
        self.open_page(ctrl.page)
        ctrl.pageChanged.connect(self.open_page)

    def advanced_page(self, ctrl, phone):
        page = QWidget()
        col = layout(QVBoxLayout, page, 10, (5, 10, 5, 14))
        col.addWidget(page_header("Advanced Tools", "Model forecasts, training data and the isolated simulation lab."))
        self.advanced_links = {}
        for title, detail, target, symbol in (
            ("AI Forecast", "View the trained weather model and its latest prediction.", 3, "spark"),
            ("Dataset & Training", "Review weather data and run LSTM training or evaluation.", 4, "db"),
            ("Simulation Lab", "Try weather scenarios without changing live device state.", 10, "chip"),
        ):
            card = GlassCard(ctrl)
            row = layout(QHBoxLayout, card, 10, (14, 10, 12, 10))
            text = layout(QVBoxLayout, gap=3)
            row.addLayout(text, 1)
            text.addWidget(caption(title, 16, True))
            description = caption(detail, 12, False, SOFT)
            description.setWordWrap(True)
            text.addWidget(description)
            open_button = Button(ctrl, "Open", symbol, "main", 40)
            open_button.clicked.connect(lambda _, index=target: ctrl.navigate(index))
            row.addWidget(open_button)
            self.advanced_links[target] = open_button
            col.addWidget(card)
        col.addStretch()
        return page

    def ensure(self,i):
        if i not in self.loaded:
            page = self.factories[i](self.ctrl,self.phone)
            self.loaded[i] = page
            old = self.widget(i)
            self.removeWidget(old)
            old.deleteLater()
            self.insertWidget(i,page if i==6 else Scrolling(page))
            binding = getattr(self.window(),"palette_binding",None)
            if binding:
                binding.refresh()
        return self.loaded[i]

    def open_page(self,i):
        if self.isVisible() or i==0:
            self.ensure(i)
        self.setCurrentIndex(i)

    def showEvent(self,event):
        self.open_page(self.ctrl.page)
        self.ensure(self.ctrl.page)
        self.setCurrentIndex(self.ctrl.page)
        super().showEvent(event)

    dashboard = property(lambda self:self.ensure(0))
    devices = property(lambda self:self.ensure(1))
    weather = property(lambda self:self.ensure(2))
    ai = property(lambda self:self.ensure(3))
    data = property(lambda self:self.ensure(4))
    settings = property(lambda self:self.ensure(5))
    history = property(lambda self:self.ensure(6))
    rules = property(lambda self:self.ensure(7))

    def about_page(self,ctrl,phone):
        about = QWidget()
        form = layout(QVBoxLayout, about, GAP, (5,10,5,14))
        form.addWidget(page_header("About Project", "Smart Home AI   /   Pixel V3"))
        brand = GlassCard(ctrl)
        identity = layout(QVBoxLayout if phone else QHBoxLayout, brand, GAP, (PAD,PAD,PAD,PAD))
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "v2/branding/hcmute_logo.png")).scaled(
            86, 86, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        identity.addWidget(logo)
        school = caption("HCM-UTE", 18, True)
        identity.addWidget(school, 1)
        form.addWidget(brand)
        for title, lines in (
            ("Student project by", ("Full name: Not published", "Student ID: Not published",
                                    "Cohort: K24", "Major: Computer Engineering")),
            ("Project overview", ("Four simulated devices share one state across Desktop and Mobile.",
                                 "Open-Meteo provides outdoor weather. LSTM forecasts temperature and humidity one hour ahead.",
                                 "Python · PyQt5 · SQLite · PyTorch · pyqtgraph")),
        ):
            card = GlassCard(ctrl)
            body = layout(QVBoxLayout, card, 7, (PAD,15,PAD,15))
            body.addWidget(caption(title, 16, True, BLUE))
            for detail in lines:
                copy = caption(detail, 14, False, SOFT)
                copy.setWordWrap(True)
                body.addWidget(copy)
            form.addWidget(card)
        form.addStretch()
        return about

    def minimumSizeHint(self):
        return QSize(0, 0)
