"""Native 590 × 332 pixel art. Build reusable transparent sprites once."""
from functools import lru_cache
from math import cos, sin, pi

import numpy as np
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPolygon, QPixmap

from widgets.drawing import ASSETS


def polygon(p, color, *points):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygon([QPoint(x, y) for x, y in points]))


@lru_cache(maxsize=8)
def background(name):
    image = QPixmap(str(ASSETS / "pixel_room" / f"room_{name}.png"))
    if image.isNull():
        raise FileNotFoundError(name)
    return image


@lru_cache(maxsize=8)
def lamp_off(name):
    # Neutralize the source's baked amber spill, retaining wall and fabric texture.
    img = background(name).copy(0, 100, 133, 182).toImage().convertToFormat(QImage.Format_RGBA8888)
    data = img.bits()
    data.setsize(img.byteCount())
    rgb = np.frombuffer(data, np.uint8).reshape(182, 133, 4)[:, :, :3]
    y, x = np.ogrid[:182, :133]
    falloff = np.clip(1 - ((x-46)/86)**2 - ((y-93)/88)**2, 0, 1)**2
    dark = name in ("night", "rain_night")
    rgb[:] = np.clip(rgb * (1 - falloff[..., None] *
                    np.array([.66, .49, .24] if dark else [.38, .23, .04])), 0, 255)
    p = QPainter(img)
    # Replace the illuminated shade, rim, finial and brass stem with unlit material.
    fabric = ("#564453", "#796064", "#9b7771") if dark else ("#805a46", "#ac8365", "#c8a480")
    p.fillRect(42, 59, 10, 6, QColor("#493338"))
    polygon(p, "#38272a", (16,104),(31,62),(62,62),(78,104),(62,110),(30,110))
    for i in range(6):
        a, b = 32+i*5, 19+i*9
        polygon(p, fabric[(0,1,2,2,1,0)[i]], (a,65),(a+5,65),(b+10,105),(b,105))
        p.fillRect(b, 104, 8, 2, QColor(fabric[0]))
    p.fillRect(32, 64, 30, 2, QColor(fabric[2]))
    p.fillRect(42, 108, 10, 21, QColor("#462e27"))
    p.fillRect(45, 109, 3, 18, QColor("#896049"))
    p.end()
    return QPixmap.fromImage(img)


@lru_cache(maxsize=8)
def open_view(name):
    # Reconstruct the view behind the central rail using adjacent sky and roof pixels.
    image = background(name).copy(188, 31, 254, 141)
    p = QPainter(image)
    p.drawPixmap(120, 0, background(name), 295, 31, 13, 141)
    p.drawPixmap(133, 0, background(name), 322, 31, 3, 141)
    p.end()
    return image


@lru_cache(maxsize=1)
def grille():
    sprite = QPixmap(70, 74)
    sprite.fill(Qt.transparent)
    p = QPainter(sprite)
    p.setPen(QColor("#cfbdae"))
    for k in range(28):
        angle = pi*k/14
        p.drawLine(35, 37, 35+round(31*cos(angle)), 37+round(33*sin(angle)))
    for r in (11, 26, 31):
        p.drawEllipse(QPoint(35, 37), r, r+2)
    p.setBrush(QColor("#dfcbb6"))
    p.setPen(QColor("#725346"))
    p.drawEllipse(QPoint(32, 37), 8, 10)
    p.end()
    return sprite


@lru_cache(maxsize=32)
def rotor(frame):
    sprite = QPixmap(70, 74)
    sprite.fill(Qt.transparent)
    p = QPainter(sprite)
    p.translate(35, 37)
    p.setBrush(QColor("#45383b"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPoint(), 31, 33)
    p.rotate(frame * 120 / 32)
    for _ in range(3):
        polygon(p, "#998c84", (-5,-4),(-13,-17),(-9,-25),(3,-29),(12,-24),(6,-9))
        polygon(p, "#c3b2a6", (-12,-17),(-8,-24),(3,-28),(7,-26),(-6,-21))
        p.rotate(120)
    p.end()
    return sprite
