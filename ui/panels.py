"""Overview, live event stream and controls reused by both layouts."""

from datetime import datetime, timedelta

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QScroller,
    QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from widgets.buttons import Button
from widgets.theme import GAP, TITLE, CAPTION
from widgets.device_card import DeviceCard
from widgets.drawing import (
    ACCENTS,
    BLUE,
    MINT,
    MUTED,
    SOFT,
    VIOLET,
    WHITE,
    box,
    color,
    font,
    glow,
    gradient,
    icon,
    label,
    painter,
)
from widgets.glass_card import GlassCard


def layout(klass, parent=None, gap=0, margins=(0, 0, 0, 0)):
    result = klass(parent)
    result.setContentsMargins(*margins)
    result.setSpacing(gap)
    return result


def caption(text, px=18, bold=True, tint=WHITE):
    title = QLabel(text)
    title.setTextFormat(Qt.PlainText)
    title.setFont(font(px, bold, -0.35 if bold else 0))
    title.setProperty("tone", tint)
    title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return title


def page_header(title, description):
    header = QWidget()
    col = layout(QVBoxLayout, header, 3, (4, 2, 4, 6))
    col.addWidget(caption(title, TITLE))
    detail = caption(description, CAPTION, False, SOFT)
    detail.setWordWrap(True)
    col.addWidget(detail)
    return header


class Metric(GlassCard):
    def __init__(self, ctrl, key, phone):
        super().__init__(ctrl, shadow=not phone)
        self.key, self.phone = key, phone
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(79 if phone else 104)
        ctrl.manager.countsChanged.connect(self.sync)
        self.sync(*ctrl.manager.counts)

    def sync(self, total, active):
        self.value = (total, active, total - active)[self.key]
        self.update()

    def paintEvent(self, event):
        p = painter(self)
        w, h, i = self.width(), self.height(), self.key
        title = ("Total", "Active", "Inactive")[i]
        sym, c = (("stack", BLUE), ("power", MINT), ("pause", VIOLET))[i]
        if self.phone:
            if i:
                p.setPen(QPen(color(WHITE, 0.14)))
                p.drawLine(0, 19, 0, h - 19)
            icon(p, sym, w / 2 - 15, 28, 19, c)
            label(p, QRectF(w / 2 + 2, 10, w / 2 - 3, 35), str(self.value), 23, WHITE, True)
            label(p, QRectF(0, 43, w, 23), title, 12, SOFT, align=Qt.AlignCenter)
        else:
            self.panel(p)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 19, 19)
            p.setClipPath(clip)
            # Keep summary icons legible against the glass surface.
            side = 52 if w >= 250 else 44
            x = 21 if w >= 250 else 14
            r = QRectF(x, (h - side) / 2, side, side)
            box(p, r, 16, gradient(r, color(c, 0.27), color(c, 0.07)), color(c, 0.25))
            icon(p, sym, r.center().x(), h / 2, 26, c)
            left = x + side + 16
            label(
                p,
                QRectF(left, h / 2 - 34, w - left - 4, 23),
                title + " Devices",
                14 if w > 234 else 13,
                SOFT,
            )
            label(p, QRectF(left, h / 2 - 10, w - left - 4, 43), str(self.value), 32, WHITE, True)
        p.end()


class Overview(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        outer = layout(QVBoxLayout, self)
        if phone:
            panel = GlassCard(ctrl)
            outer.addWidget(panel)
            row = layout(QHBoxLayout, panel)
        else:
            row = layout(QHBoxLayout, gap=16)
            outer.addLayout(row)
        self.metrics = [Metric(ctrl, i, phone) for i in range(3)]
        for m in self.metrics:
            row.addWidget(m, 1)
        self.setFixedHeight(79 if phone else 104)


class DeviceGrid(QWidget):
    def __init__(self, ctrl, phone):
        super().__init__()
        self.cards = {}
        grid = layout(QGridLayout, self, 12 if phone else GAP)
        for i, d in enumerate(ctrl.manager.devices.values()):
            self.cards[d.id] = card = DeviceCard(ctrl, d, phone)
            grid.addWidget(card, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
            grid.setRowStretch(i // 2, 1)


class Actions(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        row = layout(QHBoxLayout, self, 10)
        self.on = Button(ctrl, "Turn All ON", "power", "main", 48)
        self.off = Button(ctrl, "Turn All OFF", "off", "glass", 48)
        row.addWidget(self.on, 1)
        row.addWidget(self.off, 1)
        self.on.clicked.connect(lambda: ctrl.manager.set_all(True))
        self.off.clicked.connect(lambda: ctrl.manager.set_all(False))
        self.setFixedHeight(48)


def draw_entry(p, ctrl, entry, r, full):
    stamp = entry.time.astimezone()
    w, y = r.width(), r.center().y()
    d = ctrl.manager.devices.get(entry.device_id)
    sym = d.icon if d else "chip"
    c = ACCENTS.get(sym, BLUE)
    x = r.left()
    size = 34
    box(p, QRectF(x, y - 17, size, size), 11, color(c, 0.11))
    icon(p, sym, x + 17, y, 18, c)
    dy = 11
    line = ctrl.time_text(stamp)
    if stamp.date() != datetime.now().date() or full:
        line = stamp.strftime("%d %b %Y") + "  ·  " + line
    source = "AI suggestion" if entry.source == "Suggested" else entry.source
    source_tint = {"Manual": SOFT, "Suggested": BLUE, "Auto": MINT}.get(entry.source, SOFT)
    if full and w < 580:
        line = stamp.strftime("%d/%m/%y") + " · " + ctrl.time_text(stamp, seconds=False)
    line = source + " / " + line
    if full and w >= 580:
        label(p, QRectF(x + 48, y - 23, w - 367, 23), entry.name, 15, WHITE, True)
        label(p, QRectF(x + 48, y + 1, w - 340, 22),
              entry.reason or "Manual control", 12, SOFT)
        label(p, QRectF(r.right() - 298, y - 14, 238, 28), line, 12, source_tint)
    elif full:
        label(p, QRectF(x+44,y-31,w-101,22), entry.name, 13, WHITE, True)
        label(p, QRectF(x+44,y-9,w-99,20), line, 10 if w < 320 else 11, source_tint)
        label(p, QRectF(x+44,y+11,w-48,20), entry.reason or "Manual control", 11, BLUE)
    else:
        label(p, QRectF(x+45,y-dy-7,w-100,20), entry.name, 13, WHITE, True)
        label(p, QRectF(x+45,y,w-98,18), line, 11 if w < 300 else 12, source_tint)
    c = MINT if entry.enabled else SOFT
    badge = QRectF(r.right() - 49, y - 12, 49, 24)
    box(p, badge, 9, color(c, 0.12))
    label(
        p,
        badge,
        ("OPEN" if entry.enabled else "CLOSED")
        if entry.device_id == 4
        else ("ON" if entry.enabled else "OFF"),
        11,
        c,
        True,
        Qt.AlignCenter,
    )


class Recent(GlassCard):
    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.setMinimumHeight(233)
        self.open = Button(ctrl, "View all", "arrow", "link", 36)
        self.open.setParent(self)
        self.open.setFixedWidth(90)
        self.open.clicked.connect(lambda: ctrl.navigate(6))
        ctrl.manager.activity.connect(self.refresh)
        ctrl.preferencesChanged.connect(self.update)
        self.refresh()

    def refresh(self):
        self.entries = self.ctrl.log.recent(6)
        self.update()

    def resizeEvent(self, event):
        self.open.move(self.width() - 102, 11)

    def paintEvent(self, event):
        p = painter(self)
        self.panel(p)
        w, h = self.width(), self.height()
        label(p, QRectF(20, 14, w - 118, 30), "Activity Log", 17, WHITE, True)
        if not self.entries:
            y = h / 2 + 7
            glow(p, w / 2, y - 32, 83, BLUE, 0.12)
            icon(p, "history", w / 2, y - 32, 38, BLUE)
            label(p, QRectF(0, y, w, 28), "No activity yet", 15, WHITE, True, Qt.AlignCenter)
            label(
                p,
                QRectF(0, y + 29, w, 22),
                "Toggle a device to start.",
                13,
                SOFT,
                align=Qt.AlignCenter,
            )
        else:
            n = min(6, max(1, (h - 62) // 57))
            step = min(74, (h - 62) / n)
            for i, e in enumerate(self.entries[:n]):
                y = 52 + i * step
                p.setPen(QPen(color(WHITE, 0.085)))
                p.drawLine(20, int(y), w - 20, int(y))
                draw_entry(p, self.ctrl, e, QRectF(19, y, w - 38, step), False)
        p.end()


class EntryDelegate(QStyledItemDelegate):
    def __init__(self, ctrl, parent):
        super().__init__(parent)
        self.ctrl = ctrl

    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect)
        draw_entry(p, self.ctrl, index.data(Qt.UserRole), r.adjusted(6, 0, -6, 0), True)
        p.setPen(QPen(color(WHITE, 0.095)))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        p.restore()

    def sizeHint(self, option, index):
        return QSize(0, 70)


class History(GlassCard):
    def __init__(self, ctrl):
        super().__init__(ctrl, shadow=False)
        col = layout(QVBoxLayout, self, 4, (14, 14, 14, 14))
        col.addWidget(page_header("Activity History", "Filter commands by device, source and time."))
        filters = layout(QHBoxLayout, gap=5)
        col.addLayout(filters)
        self.device, self.source, self.period = QComboBox(), QComboBox(), QComboBox()
        self.device.addItems(["Device", "Fan", "AC", "Light", "Window"])
        self.source.addItems(["Source", "Manual", "AI suggestion", "Auto"])
        for index, source in enumerate((None, "Manual", "Suggested", "Auto")):
            self.source.setItemData(index, source)
        self.period.addItems(["All time", "24 h", "7 days", "30 days"])
        for field in (self.device, self.source, self.period):
            field.setProperty("translateItems", [field.itemText(i) for i in range(field.count())])
            field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            field.setFixedHeight(44)
            field.currentIndexChanged.connect(self.refresh)
            field.currentTextChanged.connect(field.setToolTip)
            filters.addWidget(field, 1)
        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setItemDelegate(EntryDelegate(ctrl, self.list))
        QScroller.grabGesture(self.list.viewport(), QScroller.TouchGesture)
        self.empty = caption("No matching activity", 16, False, SOFT)
        self.empty.setAlignment(Qt.AlignCenter)
        col.addWidget(self.empty, 1)
        col.addWidget(self.list, 1)
        self.more = Button(ctrl, "Load older events", "history")
        col.addWidget(self.more)
        self.more.clicked.connect(self.add_batch)
        ctrl.manager.activity.connect(self.refresh)
        ctrl.preferencesChanged.connect(self.list.viewport().update)

    def showEvent(self, event):
        self.refresh()

    def refresh(self):
        if self.isVisible():
            days = (0, 1, 7, 30)[self.period.currentIndex()]
            self.since = datetime.now().astimezone() - timedelta(days=days) if days else None
            self.list.clear()
            self.add_batch()
            self.list.scrollToTop()

    def add_batch(self):
        entries = self.ctrl.log.recent(
            101, self.list.count(), self.device.currentIndex(),
            (self.source.currentData() or self.source.currentText()) if self.source.currentIndex() else None,
            self.since
        )
        for entry in entries[:100]:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, entry)
            item.setToolTip(f"{entry.source} {entry.reason} / Device {entry.device_id:02d} · {entry.name}")
            self.list.addItem(item)
        self.empty.setVisible(not self.list.count())
        self.list.setVisible(bool(self.list.count()))
        self.more.setVisible(len(entries) > 100)
