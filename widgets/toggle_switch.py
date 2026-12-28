from widgets.theme import ThemeManager
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtProperty
from PyQt5.QtWidgets import QAbstractButton

from widgets.drawing import BLUE, WHITE, animate, box, color, mix, painter, target
from widgets.theme import ACTIVE


class ToggleSwitch(QAbstractButton):
    """The whole 62 x 46 area is clickable, including the margin around the track."""

    def __init__(self, controller, title):
        super().__init__()
        self.ctrl = controller
        self.setAccessibleName(title)
        self.setCheckable(True)
        self.setFixedSize(62, 46)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self._progress = 0.0
        self.slide = animate(self, b"progress", 205)
        self.toggled.connect(self._move)

    @pyqtProperty(float)
    def progress(self):
        return self._progress

    @progress.setter
    def progress(self, v):
        self._progress = v
        self.update()

    def _move(self, checked):
        target(self.slide, checked, self.ctrl.motion)

    def hideEvent(self, event):
        self.slide.stop()
        self.progress = float(self.isChecked())
        super().hideEvent(event)

    def paintEvent(self, event):
        p = painter(self)
        p.scale(self.width()/62,self.height()/46)
        v = self.progress
        r = QRectF(3, 7, 56, 32)
        if self.hasFocus() and self.focusReasonKeyboard():
            box(p, r.adjusted(-2, -2, 2, 2), 18, Qt.NoBrush, BLUE, 1.6)
        g = mix(ThemeManager.current.switch_off, ACTIVE, v)
        box(p, r, 7, g, color(WHITE, 0.38 if self.underMouse() else 0.15))
        x = 19 + 24 * v
        p.setPen(Qt.NoPen)
        p.setBrush(color("#07142d", 0.27))
        p.drawEllipse(QPointF(x, 24.6), 12.5, 12.5)
        p.setBrush(color(ThemeManager.cream))
        radius = 10.9 if self.isDown() else 12
        p.drawEllipse(QPointF(x, 23), radius, radius)
        p.end()

    def focusInEvent(self, event):
        self._keyboard = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def focusReasonKeyboard(self):
        return getattr(self, "_keyboard", False)
