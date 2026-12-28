"""Small vector drawing helpers. Coordinates use Qt logical pixels."""

from functools import lru_cache
from pathlib import Path

from PyQt5.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PyQt5.QtSvg import QSvgRenderer

from widgets.theme import ThemeManager, ACCENTS, BLUE, INK as WHITE, MINT, MUTED, SOFT, VIOLET

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


_family = "Inter"


def install_fonts(app):
    global _family
    for f in (ASSETS / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    available = set(QFontDatabase().families())
    _family = next((f for f in ("Inter", "Segoe UI") if f in available), app.font().family())
    app.setFont(font(14))


def font(px, bold=False, spacing=0):
    f = QFont(_family)
    f.setPixelSize(int(px))
    f.setWeight(QFont.Bold if bold else QFont.Normal)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def color(c, opacity=1):
    v = QColor(ThemeManager.resolve(c))
    v.setAlphaF(max(0, min(1, opacity)))
    return v


def mix(a, b, t):
    x, y = color(a), color(b)
    return QColor.fromRgbF(*(s + (e - s) * t for s, e in zip(x.getRgbF(), y.getRgbF())))


def label(p, rect, text, px=14, c=WHITE, bold=False, align=Qt.AlignLeft, spacing=0):
    f = font(px, bold, spacing)
    p.setFont(f)
    p.setPen(QColor(ThemeManager.resolve(c)))
    p.drawText(
        QRectF(rect),
        align | Qt.AlignVCenter | Qt.TextSingleLine,
        QFontMetrics(f).elidedText(ThemeManager.translate(text), Qt.ElideRight, max(0, int(rect.width()))),
    )


@lru_cache(maxsize=128)
def vector(name, tint):
    if name.startswith("kit/"):
        data = (ASSETS / "v2/icons" / (name[4:] + "_light.svg")).read_bytes()
        data = data.replace(b"#E2E8F0", b"#ffffff")
    else:
        data = (ASSETS / "icons" / (name + ".svg")).read_bytes()
    if tint:
        data = data.replace(b"#ffffff", tint.encode())
    return QSvgRenderer(data)


def icon(p, name, cx, cy, size, tint=None, angle=0):
    p.save()
    p.translate(cx, cy)
    if angle:
        p.rotate(angle)
    vector(name, ThemeManager.resolve(tint)).render(p, QRectF(-size / 2, -size / 2, size, size))
    p.restore()


def gradient(rect, a, b):
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, QColor(a))
    g.setColorAt(1, QColor(b))
    return g


def box(p, rect, radius, fill, edge=None, width=1):
    p.setBrush(fill)
    p.setPen(QPen(QColor(ThemeManager.resolve(edge)), width) if edge else Qt.NoPen)
    p.drawRoundedRect(QRectF(rect), radius, radius)


def glow(p, x, y, r, tint, alpha):
    g = QRadialGradient(QPointF(x, y), r)
    g.setColorAt(0, color(tint, alpha))
    g.setColorAt(0.55, color(tint, alpha * 0.42))
    g.setColorAt(1, color(tint, 0))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(x, y), r, r)


def painter(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    return p


def animate(obj, prop, duration=200):
    a = QPropertyAnimation(obj, prop, obj)
    a.setDuration(duration)
    a.setEasingCurve(QEasingCurve.InOutCubic)
    return a


def target(a, new, motion=True):
    a.stop()
    obj, key = a.targetObject(), bytes(a.propertyName()).decode()
    if not motion or not obj.isVisible():
        obj.setProperty(key, float(new))
        return
    a.setStartValue(float(obj.property(key)))
    a.setEndValue(float(new))
    a.start()
