from datetime import datetime
from widgets.theme import ThemeManager
from functools import partial
from core.sky import VN

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QPixmap
from widgets.drawing import ASSETS
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.panels import layout
from widgets.buttons import Button
from widgets.drawing import (
    BLUE,
    MINT,
    MUTED,
    SOFT,
    WHITE,
    box,
    color,
    glow,
    icon,
    label,
    painter,
)


class Header(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.ctrl, self.phone = ctrl, phone
        self.now = datetime.now(VN)
        self.logo = QPixmap(str(ASSETS / "v2/branding/hcmute_logo.png"))
        self.setFixedHeight(96 if phone else 82)
        if phone:
            self.action = Button(ctrl, "Desktop mode", "monitor", "glass", 44)
            self.action.clicked.connect(lambda: ctrl.requestMode.emit(False))
        else:
            self.action = Button(ctrl, "Settings", "kit/settings", "avatar", 44)
            self.action.clicked.connect(lambda: ctrl.navigate(5))
        self.action.setParent(self)
        self.action.setFixedWidth(44)
        self.action.setToolTip(self.action.text())
        self.action.compact = True
        ctrl.climate.locationChanged.connect(self.update)
        ctrl.tick.connect(self.clock)
        ctrl.automation.changed.connect(self.update)

    def resizeEvent(self, event):
        self.action.move(self.width() - 53, 2 if self.phone else (self.height()-44)//2)

    def clock(self, now):
        self.now = now
        self.update()

    def paintEvent(self, event):
        p = painter(self)
        w = self.width()
        mobile = self.phone
        p.fillRect(self.rect(), color(ThemeManager.current.header))
        # Use the same circular seal at both breakpoints.
        seal = QRectF(7, 8, 46, 46) if mobile else QRectF(3, (self.height()-56)/2, 56, 56)
        clip = QPainterPath()
        clip.addEllipse(seal)
        p.save()
        p.setClipPath(clip)
        p.drawPixmap(seal, self.logo, QRectF(65, 0, 323, 323))
        p.restore()
        x = 60 if mobile else 72
        line = "TRƯỜNG ĐẠI HỌC CÔNG NGHỆ KỸ THUẬT TP.HCM"
        sub = "Computer Engineering · IoT & Smart Systems"
        mode = ("Manual", "Recommendation", "Auto")[self.ctrl.automation.mode]
        label(p, QRectF(x, 4, 170, 25), "HCM-UTE", 17 if mobile else 20, WHITE, True)
        if mobile:
            label(p, QRectF(x, 26, w-x-52, 15), line[:24], 10, "#E2E8F0", True)
            label(p, QRectF(x, 40, w-x-46, 15), line[24:].strip(), 10, "#E2E8F0", True)
            label(p, QRectF(x, 54, w-x-3, 16), sub, 11, SOFT)
            label(p, QRectF(9, 71, w-77, 21), "Smart Home AI   /   Simulation", 12, WHITE, True)
            label(p, QRectF(w-91, 71, 81, 21), self.ctrl.time_text(self.now, False), 12, BLUE, True, Qt.AlignRight)
        else:
            label(p, QRectF(x, 28, 262, 18), "Trường Đại học Công nghệ Kỹ thuật TP.HCM", 11, WHITE)
            badge = QRectF(x, 49, 211, 18)
            box(p, badge, 9, color(WHITE, .07), color(WHITE, .13))
            label(p, badge, sub, 10, SOFT, align=Qt.AlignCenter)
            mid = 328 if w >= 900 else 315
            p.setPen(color(WHITE, .17))
            p.drawLine(mid - 17, 14, mid - 17, self.height() - 14)
            label(p, QRectF(mid, 6, 230, 39), "Smart Home", 26, WHITE, True, spacing=-.45)
            left = mid
            for title, tint, width in [("●  Simulation", MINT, 82), (mode, BLUE, 109 if len(mode)>8 else 58),
                                       (self.ctrl.climate.city[0], SOFT, 108)]:
                if left + width > w - 211:
                    break
                chip = QRectF(left, 48, width, 19)
                box(p, chip, 9, color(tint, .10), color(tint, .24))
                label(p, chip, title, 10, tint, True, Qt.AlignCenter)
                left += width + 6
            label(p, QRectF(w-235, 12, 163, 32), self.ctrl.time_text(self.now), 22, WHITE, True, Qt.AlignRight)
            label(p, QRectF(w-241, 43, 169, 21), self.now.strftime(self.ctrl.room.tr_text("%A, %d %b %Y","%d/%m/%Y")), 11, SOFT, align=Qt.AlignRight)
        p.end()


class Navigation(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.phone, self.ctrl = phone, ctrl
        if not phone:
            self.setToolTip("Collapse / Expand")
        self.small = False
        if phone:
            buttons = [
                ("Home", "dashboard", 0),
                ("Devices", "devices", 1),
                ("Weather", "weather", 2),
                ("Advanced", "automation", 11),
                ("Settings", "settings", 5),
                ("History", "history", 6),
            ]
            self.setFixedHeight(64)
            menu = layout(QHBoxLayout, self, 0, (0, 2, 0, 2))
        else:
            buttons = [
                ("Dashboard", "dashboard", 0),
                ("Device Control", "devices", 1),
                ("Weather", "weather", 2),
                ("Settings", "settings", 5),
                ("Activity History", "history", 6),
                ("Smart Automation", "automation", 7),
                ("About Project", "info", 8),
                ("Scenes", "home", 9),
                ("Advanced", "automation", 11),
            ]
            self.setFixedWidth(198)
            menu = layout(QVBoxLayout, self, 4, (8, 69, 8, 20))
        self.buttons = []
        self.page_ids = []
        for title, symbol, page in buttons:
            symbol = "kit/" + symbol
            b = Button(ctrl, title, symbol, "bottom" if phone else "nav", 60 if phone else 36)
            b.setCheckable(True)
            b.setToolTip(title)
            b.clicked.connect(partial(self.navigate, page))
            self.buttons.append(b)
            self.page_ids.append(page)
            menu.addWidget(b)
        if not phone:
            menu.addStretch()
            self.mode = Button(ctrl, "Mobile Mode", "kit/mobile", "mode", 43)
            self.mode.setToolTip("Mobile Mode")
            self.mode.clicked.connect(lambda: ctrl.requestMode.emit(True))
            menu.addWidget(self.mode)
        ctrl.pageChanged.connect(self.mark)
        self.mark(ctrl.page)

    def navigate(self, i):
        self.ctrl.navigate(i)
        self.mark(i)

    def mark(self, i):
        if i in (3, 4, 10, 11):
            i = 11
        for j, btn in enumerate(self.buttons):
            btn.setChecked(self.page_ids[j] == i)

    def mousePressEvent(self,event):
        if not self.phone and event.y()<70:
            self.parentWidget().fold()

    def collapse(self, small):
        if self.small != small:
            self.small = small
            self.setFixedWidth(72 if small else 198)
            self.layout().setContentsMargins(10, 62 if small else 69, 10, 18)
            for b in self.buttons + [self.mode]:
                b.compact = small
                b.update()
            self.update()

    def paintEvent(self, event):
        p = painter(self)
        w, h = self.width(), self.height()
        if self.phone:
            box(
                p,
                QRectF(self.rect()).adjusted(1, 1, -1, -1),
                19,
                color(ThemeManager.current.sidebar),
                color(WHITE, 0.16),
            )
        else:
            p.fillRect(self.rect(), color(ThemeManager.current.sidebar))
            p.setPen(QPen(color(WHITE, 0.10)))
            p.drawLine(w - 1, 0, w - 1, h)
            icon(p,"home",29,39,23,ThemeManager.cream)
            if not self.small:
                label(p,QRectF(48,22,w-49,34),"Smart Home AI",13,ThemeManager.cream,True)
        p.end()
