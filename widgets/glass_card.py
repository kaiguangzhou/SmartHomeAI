from widgets.theme import ThemeManager
"""Cached weather backdrop and shared translucent surfaces."""

from datetime import datetime
from math import ceil
from random import Random
from functools import lru_cache
from time import monotonic

from PyQt5.QtCore import QEvent, QRectF, Qt, QTimer, pyqtProperty
from PyQt5.QtGui import QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QGraphicsDropShadowEffect, QWidget

from core.sky import VN, scene_for
from widgets.drawing import ASSETS, MINT, WHITE, animate, box, color, glow, gradient, mix, painter, target
from widgets.theme import PANEL, RADIUS, SHADOW


def soft_shadow(widget, blur=SHADOW[0], y=SHADOW[1], opacity=SHADOW[2]):
    fx = QGraphicsDropShadowEffect(widget)
    fx.setColor(color("#010822", opacity))
    fx.setBlurRadius(blur)
    fx.setOffset(0, y)
    widget.setGraphicsEffect(fx)


class Backdrop(QWidget):
    """Paint behind child widgets without adding a mouse-catching overlay."""

    def setup_sky(self):
        self.theme = self.previous = self.cache = self.cache_key = None
        self.minute = None
        self.frames = QTimer(self)
        self.frames.setInterval(400)
        self.frames.timeout.connect(self.wave)
        self.ctrl.tick.connect(self.clock_sky)
        self.ctrl.climate.changed.connect(self.select_sky)
        self.ctrl.climate.locationChanged.connect(self.select_sky)
        self.ctrl.preferencesChanged.connect(self.select_sky)
        self.select_sky()

    def clock_sky(self, now):
        if now.replace(second=0, microsecond=0) != self.minute:
            self.select_sky(now)

    def select_sky(self, now=None):
        now = now if isinstance(now, datetime) else datetime.now(VN)
        self.minute = now.replace(second=0, microsecond=0)
        key = scene_for(self.ctrl.climate.weather, now, self.ctrl.theme)
        if key != self.theme:
            self.previous = self.theme
            self.theme = key
            self.setProperty("daylight", key.phase == "day")
            self.start = monotonic()
            self.update()
        if not self.ctrl.motion or self.isMinimized() or not self.isVisible():
            self.previous = None
        if self.previous is not None:
            self.frames.start()
        else:
            if self.frames.isActive():
                self.update()
            self.frames.stop()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and hasattr(self, "frames"):
            self.select_sky()
            for panel in self.findChildren(QWidget):
                if hasattr(panel, "update_rotation"):
                    panel.update_rotation()

    def hideEvent(self, event):
        self.frames.stop()
        self.previous = None
        super().hideEvent(event)

    def wave(self):
        if self.previous is not None:
            self.frames.stop()
            self.previous = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), color(ThemeManager.current.background))
        p.end()


class GlassCard(QWidget):
    def __init__(self, controller, interactive=False, shadow=False):
        super().__init__()
        self.ctrl = controller
        self.interactive = interactive
        self._hover = 0.0
        self.hover_animation = animate(self, b"hover", 165)


    @pyqtProperty(float)
    def hover(self):
        return self._hover

    @hover.setter
    def hover(self, v):
        self._hover = v
        self.update()

    def enterEvent(self, event):
        if self.interactive:
            target(self.hover_animation, 1, self.ctrl.motion)

    def leaveEvent(self, event):
        if self.interactive:
            target(self.hover_animation, 0, self.ctrl.motion)

    def panel(self, p, active=0.0, radius=RADIUS):
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        theme = ThemeManager.current
        fill = mix(theme.surface, theme.button_hover, min(1., active*.55+self.hover*.25))
        box(p, r, radius, fill, theme.border, 1.4)

    def paintEvent(self, event):
        p = painter(self)
        self.panel(p)
        p.end()
