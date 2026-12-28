from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.common import Header, Navigation
from ui.pages import Pages
from ui.panels import layout


class DesktopUI(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        outer = layout(QHBoxLayout, self)
        self.nav = Navigation(ctrl, False)
        outer.addWidget(self.nav)
        self.body = layout(QVBoxLayout)
        outer.addLayout(self.body, 1)
        self.header = Header(ctrl, False)
        self.body.addWidget(self.header)
        self.pages = Pages(ctrl, False)
        self.body.addWidget(self.pages, 1)
        self.folded = False
        self.adapt(1280, 800)

    def fold(self):
        self.folded = not self.folded
        self.adapt(self.width(),self.height())

    def adapt(self, width, height):
        small = width < 1120 or self.folded
        self.nav.collapse(small)
        self.nav.setFixedWidth(72 if small else max(148, min(235, round(width * .122))))
        margin = 8
        self.body.setContentsMargins(margin, 0, margin - 3, 10)
        self.header.setFixedHeight(72 if height < 650 else 80 if height < 840 else 88)
        self.pages.dashboard.compact_desktop(height)
