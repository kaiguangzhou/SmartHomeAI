from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.common import Header, Navigation
from ui.pages import Pages
from ui.panels import layout


class MobileUI(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        row = layout(QHBoxLayout, self)
        row.addStretch()
        body = QWidget()
        body.setMaximumWidth(560)
        row.addWidget(body, 100)
        row.addStretch()
        self.body = layout(QVBoxLayout, body, 0, (14, 6, 14, 11))
        self.header = Header(ctrl, True)
        self.pages = Pages(ctrl, True)
        self.nav = Navigation(ctrl, True)
        self.body.addWidget(self.header)
        self.body.addWidget(self.pages, 1)
        self.body.addSpacing(5)
        self.body.addWidget(self.nav)

    def adapt(self, width, height):
        x = 3 if width < 355 else 10
        self.body.setContentsMargins(x, 3, x, 6)
        # Reserve the room before Qt lays out the scroll area and the two device rows.
        available = min(width, 560) - 2*x - 34
        self.pages.dashboard.room.setFixedHeight(52 + round(available*332/590))
