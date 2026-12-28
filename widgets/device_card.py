from PyQt5.QtCore import QAbstractAnimation, QPointF, QRectF, Qt, pyqtProperty
from functools import lru_cache
from widgets.drawing import ASSETS
from math import cos, pi, sin

from PyQt5.QtGui import QPixmap, QFontMetrics, QPainterPath, QPen, QPolygonF, QTransform
from PyQt5.QtWidgets import QSizePolicy

from widgets.buttons import Button
from widgets.drawing import (
    ACCENTS,
    BLUE,
    MINT,
    MUTED,
    SOFT,
    WHITE,
    animate,
    color,
    font,
    glow,
    icon,
    label,
    mix,
    painter,
    target,
)
from widgets.glass_card import GlassCard
from widgets.toggle_switch import ToggleSwitch


@lru_cache(maxsize=1)
def device_tiles():
    atlas = QPixmap(str(ASSETS / "sky/devices_4x2.png"))
    w, h = atlas.width()/4, atlas.height()/2
    return {(name, bool(j)): atlas.copy(round(i*w), round(j*h), int(w), int(h))
            for i, name in enumerate(("fan", "ac", "light", "window")) for j in range(2)}


@lru_cache(maxsize=8)
def equipment(icon, enabled):
    # Original fan guard and window hinges match the procedural animation.
    if icon in ("fan", "window"):
        state = "on" if enabled else "off"
        art = QPixmap(str(ASSETS / "v2/devices" / f"{icon}_{state}.png"))
        if not art.isNull():
            return art
    return device_tiles()[icon, enabled]


@lru_cache(maxsize=32)
def scaled_device(icon, enabled, pixels):
    return equipment(icon, enabled).scaledToHeight(pixels, Qt.SmoothTransformation)


class Rotation(QAbstractAnimation):
    """Retain the Qt pause/resume lifecycle and cap continuous painting at 24 fps."""

    def __init__(self, panel):
        super().__init__(panel)
        self.period = 1040 if panel.device.icon == "fan" else 1900
        self.last = -42
        self.setLoopCount(-1)

    def duration(self):
        return self.period

    def updateCurrentTime(self, ms):
        elapsed = self.currentTime()
        if elapsed < self.last or elapsed - self.last >= 42:
            self.last = elapsed
            self.parent().angle = 360 * ms / self.period


class DevicePanel(GlassCard):
    """Shared controls for the dashboard tile and the device list row."""

    def __init__(self, ctrl, device, phone=False, row=False):
        super().__init__(ctrl, interactive=True)
        self.device, self.phone = device, phone
        self.viewport = None
        self._level = float(device.enabled)
        self._angle = 0.0
        self.light = animate(self, b"level", 280 if device.icon == "window" else 220)
        self.spin = Rotation(self)
        self.edit = Button(
            ctrl, "Rename", "edit", "glass" if row and not phone else "tool", 44 if phone else 42 if row else 40
        )
        self.edit.setParent(self)
        self.edit.setFixedWidth((44 if phone else 115) if row else 44 if phone else 40)
        self.edit.clicked.connect(lambda: ctrl.requestRename.emit(device.id))
        ctrl.room.changed.connect(self.update_rotation)
        self.toggle = ToggleSwitch(ctrl, device.name)
        self.toggle.setParent(self)
        self.toggle.clicked.connect(lambda on: ctrl.manager.set_device(device.id, on))
        ctrl.manager.changed.connect(self._sync_controls)
        ctrl.preferencesChanged.connect(self.update_rotation)
        self._sync_controls(device)

    @pyqtProperty(float)
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        self._level = value
        self.update()

    @pyqtProperty(float)
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, value):
        self._angle = value
        self.update()

    def _sync_controls(self, device):
        if device.id != self.device.id:
            return
        self.device = device
        self.setToolTip(device.name if len(device.name) > 13 else "")
        self.toggle.setAccessibleName(device.name)
        self.edit.setToolTip("Rename " + device.name)
        self.edit.setAccessibleName("Rename " + device.name)
        self.toggle.setChecked(device.enabled)
        if self.level != float(device.enabled) or self.light.state() == QAbstractAnimation.Running:
            target(self.light, device.enabled, self.ctrl.motion and self.isVisible()
                   and not self.window().isMinimized())
        self.update_rotation()
        self.update()

    def showEvent(self, event):
        self.update_rotation()

    def hideEvent(self, event):
        self.spin.stop()
        self.light.stop()
        self.level = float(self.device.enabled)
        super().hideEvent(event)

    def update_rotation(self):
        if not self.ctrl.motion or self.ctrl.room.animation == "off" or self.window().isMinimized():
            self.light.stop()
            self.level = float(self.device.enabled)
        rotate = (
            self.isVisible()
            and not self.window().isMinimized()
            and self.ctrl.motion and self.ctrl.room.animation == "on"
            and self.device.icon in ("fan", "ac")
            and self.device.enabled
            and (self.viewport is None or self.viewport.rect().intersects(
                self.rect().translated(self.mapTo(self.viewport, self.rect().topLeft()))))
        )
        if rotate and self.spin.state() != QAbstractAnimation.Running:
            self.spin.start()
        elif not rotate:
            self.spin.stop()
            self.angle = 0.0

    def draw_equipment(self, p, cx, cy, size):
        # Map the fixed centre of each pair to the same logical drawing plane.
        p.save()
        p.translate(cx, cy)
        p.scale(size / 384, size / 384)
        p.translate(-256, -192)
        device = self.device
        t = self.level
        if device.icon == "light" and t:
            glow(p, 254, 125, 248, "#FFC15E", .54 * t)
        if device.icon == "window" and 0 < t < 1:
            self.draw_window(p, t)
        else:
            tile = equipment(device.icon, device.enabled)
            sheet = tile.width() == tile.height()
            extent = 444 if sheet else 384
            art = scaled_device(device.icon, device.enabled,
                                max(1, round(size * extent / 384 * self.devicePixelRatioF())))
            dest = QRectF(34, -23 if device.icon == "ac" else -30, 444, 444) if sheet else QRectF(0, 0, 512, 384)
            p.drawPixmap(dest, art, QRectF(art.rect()))
        if device.enabled and device.icon == "fan":
            self.draw_rotor(p)
        elif device.enabled and device.icon == "ac":
            self.draw_air(p)
        p.restore()

    def draw_rotor(self, p):
        p.save()
        p.translate(257, 150)
        # Rotate only the three blades inside the fixed guard. The hub stays uncovered.
        ring = QPainterPath()
        ring.addEllipse(QPointF(), 105, 105)
        ring.addEllipse(QPointF(), 33, 33)
        p.setClipPath(ring, Qt.IntersectClip)
        p.rotate(self.angle)
        vane = QPainterPath(QPointF(24, -7))
        vane.cubicTo(60, -20, 84, -75, 101, -35)
        vane.cubicTo(125, 32, 67, 58, 22, 13)
        vane.closeSubpath()
        for _ in range(3):
            p.fillPath(vane, color("#234263", .39))
            p.setPen(QPen(color("#EEFAFF", .73), 3))
            p.drawPath(vane)
            p.rotate(120)
        p.restore()

    def draw_air(self, p):
        # Each stroke travels down from the outlet and fades at both ends.
        for j in range(7):
            phase = (self.angle / 180 + j * .36) % 1
            x = 118 + j * 40
            y = 274 + 55 * phase
            drift = (j - 3) * phase * 7
            path = QPainterPath(QPointF(x + drift, y))
            path.cubicTo(x + drift, y + 10, x + drift + 7, y + 24, x + drift, y + 35)
            p.setPen(QPen(color("#CAFAFF", .94 * sin(pi * phase)), 5, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)

    def draw_window(self, p, t):
        # Project each closed sash around its hinge onto the open view.
        opened = equipment("window", True)
        closed = equipment("window", False)
        p.drawPixmap(0, 0, opened)
        p.drawPixmap(QRectF(131, 56, 250, 261), opened, QRectF(217, 58, 77, 256))
        for hinge, direction in ((131, 1), (381, -1)):
            free = hinge + direction * 125
            edge = hinge + direction * 125 * cos(t * 1.22)
            inset = 24 * sin(t * 1.22)
            src = QPolygonF([QPointF(hinge, 56), QPointF(free, 56),
                             QPointF(free, 317), QPointF(hinge, 317)])
            dst = QPolygonF([QPointF(hinge, 56), QPointF(edge, 56 + inset),
                             QPointF(edge, 317 - inset), QPointF(hinge, 317)])
            transform = QTransform()
            if QTransform.quadToQuad(src, dst, transform):
                p.save()
                p.setWorldTransform(transform, True)
                p.drawPixmap(src.boundingRect(), closed, src.boundingRect())
                p.restore()
        # Blend into the supplied perspective rendering at the end of travel.
        p.setOpacity(t ** 4)
        p.drawPixmap(0, 0, opened)


class DeviceCard(DevicePanel):
    def __init__(self, ctrl, device, phone=False):
        super().__init__(ctrl, device, phone)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setMinimumHeight(68)

    def resizeEvent(self, event):
        w, h = self.width(), self.height()
        if h < 110:
            self.edit.setFixedSize(24,24)
            self.edit.move(w-26,3)
            self.toggle.setFixedSize(43,32)
            self.toggle.move(w-49,h-35)
            return
        self.edit.move(w - 46 if self.phone else w - 43, 0)
        self.toggle.move(w - 74 if self.phone else 14, h - (50 if self.phone else 49))

    def paintEvent(self, event):
        p = painter(self)
        w, h, d, t = self.width(), self.height(), self.device, self.level
        self.panel(p, t)
        if h < 110:
            from core.device_manager import DEFAULTS
            tr = self.ctrl.room.tr_text
            name = d.name
            if name == DEFAULTS[d.id-1].name:
                name = tr(("Fan","AC","Light","Window"),("Quạt","Máy lạnh","Đèn","Cửa sổ"))[d.id-1]
            status = tr(d.status, {"ON":"BẬT","OFF":"TẮT","OPEN":"MỞ","CLOSED":"ĐÓNG"}[d.status])
            size = min(w*.27, h*.64)
            self.draw_equipment(p, size*.62, h*.5, size)
            x = int(size*1.23)
            label(p,QRectF(x,4,w-x-24,h*.4), name,13,WHITE,True)
            label(p,QRectF(x,h-34,w-x-47,28),status,10,MINT if d.enabled else SOFT,True)
            p.end()
            return
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 19, 19)
        p.setClipPath(clip)
        if self.phone:
            size = min(h - 103, w * (.66 if d.icon == "ac" else .58), 114)
            cx, cy = w * 0.5, (h - 47) * 0.5
        else:
            if d.icon == "ac":
                size = min(.56*w, .865*h, (w-96)/1.12)
                cx, cy = w - .56*size - max(13, .06*w), .57*h
            else:
                max_height = {"fan": .94, "light": .74, "window": .865}[d.icon]
                ratio = {"fan": .65, "light": .56, "window": .77}[d.icon]
                gap = max(30, w*.11) if d.icon == "fan" else max(16, w*.07)
                size = min(h * max_height, (w - 124 - gap) / ratio, w * .49 / ratio)
                cx = w - gap - size * ratio * .5
                cy = h * (.52 if d.icon == "fan" else .59 if d.icon == "window" else .55)
                if d.icon == "light":
                    cx -= min(34, w * .09)
        accent = ACCENTS[d.icon]
        if d.icon != "light" and (t or self.hover):
            glow(p, cx, cy, size * .78, accent, .12 * t + .035 * self.hover)
        glow(p, cx, cy + size * 0.41, size * 0.44, "#060b2a", 0.37)
        self.draw_equipment(p, cx, cy, size)
        x = (13 if w < 170 else 16) if self.phone else 17
        label(
            p,
            QRectF(x, 12 if self.phone else 9 if h < 180 else 17, w - x - 42, 20),
            d.code.upper(),
            10 if self.phone else 11,
            mix(MUTED, BLUE, t),
            True,
            spacing=1.1,
        )
        if self.phone:
            label(
                p,
                QRectF(9, h - 79, w - 18, 28),
                d.name,
                15 if w >= 155 else 13,
                WHITE,
                True,
                Qt.AlignCenter,
                -0.25,
            )
            sy = h - 28
        else:
            px = 22 if w >= 380 else 20 if w >= 290 else 19
            if d.icon == "ac":
                # The angled housing is lower on the left. Reserve the upper right
                # corner for its high edge when the device has a long custom name.
                width = (w * .63 if h < 180 else w - 45) - x
            else:
                width = cx - size * ratio * .5 - x - 4
            while px > 14 and QFontMetrics(font(px, True, -.45)).horizontalAdvance(d.name) > width:
                px -= 1
            label(p, QRectF(x, 29 if h < 180 else 39, width, 25), d.name, px, WHITE, True, spacing=-.45)
            sy = min(h-60, 68 if h < 180 else 83)
        tint = mix("#a4b2cf", MINT, t)
        if t:
            glow(p, x + 5, sy, 10, MINT, t * 0.22)
        p.setBrush(tint)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(x + 5, sy), 4, 4)
        label(
            p,
            QRectF(x + 16, sy - 12, 57, 24),
            d.status,
            10 if self.phone and w < 164 else 12,
            mix(SOFT, MINT, t),
            True,
            spacing=0.5,
        )
        p.end()
