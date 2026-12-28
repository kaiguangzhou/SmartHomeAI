from PyQt5.QtCore import QRectF, Qt, pyqtProperty
from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import QAbstractButton, QSizePolicy

from widgets.theme import ThemeManager, BUTTON_RADIUS
from widgets.drawing import (
    BLUE,
    MUTED,
    WHITE,
    animate,
    box,
    color,
    font,
    gradient,
    icon,
    label,
    painter,
    target,
)


class Button(QAbstractButton):
    """SVG action button with shared hover, press and keyboard behaviour."""

    def __init__(self, ctrl, title, symbol="", kind="glass", height=46):
        super().__init__()
        self.ctrl, self.symbol, self.kind = ctrl, symbol, kind
        self.setText(title)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.compact = False
        self._intensity = 0.0
        self.anim = animate(self, b"intensity", 150)
        self.pressed.connect(lambda: target(self.anim, 2, ctrl.motion))
        self.released.connect(lambda: target(self.anim, self.underMouse(), ctrl.motion))

    @pyqtProperty(float)
    def intensity(self):
        return self._intensity

    @intensity.setter
    def intensity(self, value):
        self._intensity = value
        self.update()

    def enterEvent(self, event):
        target(self.anim, 1, self.ctrl.motion)

    def leaveEvent(self, event):
        target(self.anim, 0, self.ctrl.motion)

    def focusInEvent(self, event):
        self._keyboard = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, event):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(0.42)
        w, h, k = self.width(), self.height(), self.kind
        selected = self.isChecked()
        offset = 1 + max(self.intensity - 1, 0) * 2
        r = QRectF(self.rect()).adjusted(offset, offset, -offset, -offset)
        over = min(1, self.intensity)
        c, size, radius = WHITE, 18, BUTTON_RADIUS
        theme = ThemeManager.current
        if k in ("nav","bottom","mode"):
            c = ThemeManager.cream
            if selected:
                c = theme.text_primary
                box(p,r,radius,color(theme.button_hover),theme.border)
        elif k in ("main","avatar"):
            box(p,r,radius,color(theme.button_hover),theme.accent)
        elif k in ("link","tool"):
            c, size = BLUE, 16
        else:
            box(p,r,radius,color(theme.background),theme.border)
        if over:
            box(p, r, min(h / 2, radius) if k != "avatar" else h / 2, color(WHITE, over * 0.105))
        if self.hasFocus() and getattr(self, "_keyboard", False):
            box(p, r, radius, Qt.NoBrush, BLUE, 1.5)
        p.translate(0, 1 if self.isDown() else 0)
        if self.compact or k in ("tool", "avatar"):
            icon(p, self.symbol, w / 2, h / 2, size, c)
        elif k == "bottom":
            icon(p, self.symbol, w / 2, h / 2 - 9, size, c)
            label(
                p,
                QRectF(0, h / 2 + 5, w, 18),
                self.text(),
                9 if w < 56 else 10,
                c,
                selected,
                Qt.AlignCenter,
            )
            if selected:
                box(p, QRectF(w / 2 - 12, 1, 24, 3), 1.5, color(BLUE))
        elif k in ("nav", "mode"):
            icon(p, self.symbol, 21, h / 2, size, c)
            label(p, QRectF(40, 0, w - 42, h), self.text(), 12 if w < 174 else 14, c, selected)
            if k == "mode":
                icon(p, "right", w - 20, h / 2, 14, MUTED)
        else:
            px = (12 if w < 132 else 13) if k != "link" else 13
            text_w = QFontMetrics(font(px, True)).horizontalAdvance(self.text())
            space = size + 8 if self.symbol else 0
            x = max(4, (w - space - text_w) / 2)
            if self.symbol:
                icon(p, self.symbol, x + size / 2, h / 2, size, c)
            label(p, QRectF(x + space, 0, w - x - space - 3, h), self.text(), px, c, True)
        p.end()
