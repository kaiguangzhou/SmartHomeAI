"""Bilingual Pixel Room controls shared between desktop and phone."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.pixel_room import OPTIONS
from ui.panels import caption, layout
from widgets.buttons import Button
from widgets.glass_card import GlassCard
from widgets.pixel_room import PixelRoom
from widgets.room_sprites import background


def scenes(pref):
    return pref.tr_text(
        ["Auto weather", "Day", "Sunny", "Rain", "Night", "Fog", "Sunrise", "Sunset", "Night rain"],
        ["Theo thời tiết", "Ban ngày", "Nắng", "Mưa", "Ban đêm", "Sương mù", "Bình minh", "Hoàng hôn", "Mưa đêm"])


class RoomSettings(GlassCard):
    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.pref = ctrl.room
        col = layout(QVBoxLayout, self, 6, (16,12,16,16))
        col.addWidget(caption("Pixel Room", 17))
        self.fields = {}
        for key in ("animation", "quality", "language"):
            row = layout(QHBoxLayout, gap=4)
            col.addLayout(row)
            title = caption("", 13)
            combo = QComboBox()
            combo.setFixedHeight(40)
            combo.setMinimumWidth(118)
            row.addWidget(title, 4)
            row.addWidget(combo, 6)
            combo.activated[int].connect(lambda i, k=key: self.pref.save(k, OPTIONS[k][i]))
            self.fields[key] = title, combo
        self.pref.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        tr = self.pref.tr_text
        for key, title, values in (
            ("animation", tr("Animation", "Chuyển động"), tr(["On","Off"],["Bật","Tắt"])),
            ("quality", tr("Effects", "Hiệu ứng"), tr(["Medium","Low","High"],["Vừa","Thấp","Cao"])),
            ("language", tr("Language", "Ngôn ngữ"), ["Tiếng Việt", "English"])):
            label, combo = self.fields[key]
            label.setText(title)
            combo.setAccessibleName(title)
            combo.clear()
            combo.addItems(values)
            combo.setCurrentIndex(OPTIONS[key].index(getattr(self.pref,key)))


class RoomPanel(GlassCard):
    def __init__(self, ctrl, phone):
        super().__init__(ctrl)
        self.pref = ctrl.room
        col = layout(QVBoxLayout, self, 5, (10,7,10,10))
        header = layout(QHBoxLayout, gap=4)
        col.addLayout(header)
        self.title = caption("Pixel Room", 15)
        header.addWidget(self.title, 1)
        self.mode = QComboBox()
        self.mode.addItems(["Auto", "Custom"])
        self.mode.setFixedSize(78, 30)
        self.mode.activated.connect(self.change_mode)
        header.addWidget(self.mode)
        self.choose = Button(ctrl, "", "kit/home", "tool", 30)
        self.choose.setFixedWidth(31)
        self.choose.setToolTip("Choose Pixel Room")
        self.choose.clicked.connect(self.choose_scene)
        header.addWidget(self.choose)
        self.switch = Button(ctrl, "", "", "glass", 34)
        self.switch.setParent(self)
        self.switch.setFixedWidth(93)
        if not phone:
            header.addWidget(self.switch)
        else:
            self.switch.hide()
        settings = Button(ctrl, "", "settings", "tool", 34)
        settings.setFixedWidth(34)
        settings.clicked.connect(lambda: ctrl.navigate(5))
        header.addWidget(settings)
        self.settings = settings
        self.canvas = PixelRoom(ctrl)
        col.addWidget(self.canvas, 1)
        self.header = header
        if not phone:
            col.setContentsMargins(5, 3, 5, 5)
            col.setSpacing(2)
            self.switch.hide()
            self.settings.hide()
        ctrl.room.changed.connect(self.refresh)
        ctrl.manager.changed.connect(self.refresh)
        ctrl.climate.changed.connect(self.refresh)
        ctrl.tick.connect(self.update_title)
        self.refresh()

    def update_title(self, *_):
        name = scenes(self.pref)[OPTIONS["scene"].index(self.canvas.scene)]
        if self.pref.mode == "auto" and self.canvas.scene == "fog":
            row = self.ctrl.climate.weather.get("current") or {}
            if row.get("WeatherCode") not in (45, 48):
                name = self.pref.tr_text("Overcast", "Âm u")
        self.title.setText("Pixel Room  ·  " + name)

    def change_mode(self, index):
        if index == 0:
            self.pref.select_auto()
        else:
            self.pref.select_custom()

    def choose_scene(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.pref.tr_text("Choose Pixel Room", "Chọn căn phòng Pixel"))
        grid = QGridLayout(dialog)
        chosen = []
        for index, scene in enumerate(("day", "sunny", "rain", "night", "fog", "sunrise", "sunset", "rain_night")):
            button = QPushButton(dialog)
            button.setCheckable(True)
            button.setChecked(scene == self.pref.custom_scene)
            button.setFixedSize(176, 112)
            image = background(scene).scaled(168, 94, Qt.KeepAspectRatio, Qt.FastTransformation)
            button.setIcon(QIcon(image))
            button.setIconSize(image.size())
            button.setText(self.pref.tr_text(scene.replace("_", " ").title(), {
                "day":"Ban ngày","sunny":"Nắng","rain":"Mưa","night":"Ban đêm",
                "fog":"Sương mù","sunrise":"Bình minh","sunset":"Hoàng hôn",
                "rain_night":"Mưa đêm"}[scene]))
            button.clicked.connect(lambda _, value=scene: (chosen.append(value), dialog.accept()))
            grid.addWidget(button, index // 2, index % 2)
        if dialog.exec_() and chosen:
            self.pref.select_custom(chosen[-1])

    def refresh(self, *_):
        tr = self.pref.tr_text
        self.update_title()
        self.mode.blockSignals(True)
        self.mode.setItemText(0, tr("Auto", "Tự động"))
        self.mode.setItemText(1, tr("Custom", "Tùy chỉnh"))
        self.mode.setCurrentIndex(0 if self.pref.mode == "auto" else 1)
        self.mode.blockSignals(False)
        self.choose.setToolTip(tr("Choose Pixel Room", "Chọn căn phòng Pixel"))
        self.switch.setText(tr("Trends", "Biểu đồ"))
        self.switch.setAccessibleName(self.switch.text())
        self.settings.setAccessibleName(tr("Settings", "Cài đặt"))
