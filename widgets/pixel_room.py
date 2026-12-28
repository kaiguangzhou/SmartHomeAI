"""Pixel Room renderer. Animation uses one visible-only clock per view."""
from datetime import datetime
from functools import lru_cache
from math import sin
from time import monotonic

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PyQt5.QtWidgets import QWidget

from core.pixel_room import choose_room
from core.sky import VN
from widgets.room_sprites import background, grille, lamp_off, open_view, polygon, rotor


@lru_cache(maxsize=8)
def panel_color(scene):
    return background(scene).toImage().pixelColor(531, 22)


class PixelRoom(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl, self.settings = ctrl, ctrl.room
        self.viewport = None
        self.scene = self.previous = self.minute = None
        self.fade = self.started = monotonic()
        self.window_start = self.started - 1
        self.window_from = float(self.states[3])
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.setMinimumSize(100, 90)
        self.setMouseTracking(True)
        ctrl.tick.connect(self.tick)
        ctrl.climate.changed.connect(self.sync)
        ctrl.climate.locationChanged.connect(self.sync)
        ctrl.preferencesChanged.connect(self.sync)
        ctrl.room.changed.connect(self.sync)
        ctrl.manager.changed.connect(self.device_changed)
        self.last_open = self.states[3]
        self.sync()

    def hit(self,pos):
        scale = min(self.width()/590,self.height()/332)
        x = (pos.x()-self.width()/2)/scale+295
        y = (pos.y()-self.height()/2)/scale+166
        for device, rect in enumerate(((494,172,85,145),(450,7,116,60),
                                       (12,150,73,100),(188,31,254,146)),1):
            if QRectF(*rect).contains(x,y):
                return device

    def mouseMoveEvent(self,event):
        device = self.hit(event.pos())
        self.setCursor(Qt.PointingHandCursor if device else Qt.ArrowCursor)
        self.setToolTip(self.ctrl.manager.devices[device].name if device else "")

    def mouseReleaseEvent(self,event):
        device = self.hit(event.pos())
        if device and event.button()==Qt.LeftButton:
            manager = self.ctrl.manager
            manager.set_device(device,not manager.devices[device].enabled)

    @property
    def states(self):
        return tuple(self.ctrl.manager.devices[i].enabled for i in range(1, 5))

    @property
    def motion(self):
        return self.ctrl.motion and self.settings.animation == "on"

    def tick(self, now):
        if now.replace(second=0, microsecond=0) != self.minute:
            self.sync(now)

    def sync(self, now=None):
        now = now or datetime.now(VN)
        self.minute = now.replace(second=0, microsecond=0)
        scene = self.settings.custom_scene if self.settings.mode == "custom" else self.settings.scene
        if self.settings.mode == "auto" and scene == "auto":
            scene = choose_room(self.ctrl.climate.weather, now, self.ctrl.climate.city[1:])
        if scene != self.scene:
            self.previous, self.scene = self.scene, scene
            self.fade = monotonic()
        self.update_rotation()
        self.update()

    def opening(self):
        progress = min(1., (monotonic() - self.window_start) / .42)
        return self.window_from + (self.last_open - self.window_from) * progress

    def device_changed(self, device):
        if device.id == 4 and self.last_open != device.enabled:
            self.window_from = self.opening()
            self.window_start = monotonic()
            self.last_open = device.enabled
        self.update_rotation()
        self.update()

    def showEvent(self, event):
        self.sync()

    def hideEvent(self, event):
        self.timer.stop()
        self.previous = None

    def update_rotation(self):
        visible = self.isVisible() and not self.window().isMinimized() and (
            self.viewport is None or self.viewport.rect().intersects(
                self.rect().translated(self.mapTo(self.viewport, QPoint()))))
        if not visible or not self.motion:
            self.previous = None
            self.window_start = monotonic() - 1
            self.timer.stop()
            return
        fan, ac, _, opened = self.states
        if (fan or ac or opened or self.previous or self.scene != "day"
                or monotonic() - self.window_start < .42):
            interval = {"low": 66, "medium": 50, "high": 42}[self.settings.quality]
            if not self.timer.isActive() or self.timer.interval() != interval:
                self.timer.start(interval)
        else:
            self.timer.stop()

    def advance(self):
        if self.previous and monotonic() - self.fade >= .4:
            self.previous = None
            self.update()
        if not self.last_open and monotonic() - self.window_start >= .42 and self.window_from:
            self.window_from = 0
            self.update()
        self.update_rotation()
        # In steady scenes only the animated parts require repainting.
        if self.previous or self.scene in ("sunny", "sunset", "sunrise"):
            self.update()
            return
        scale = min(self.width()/590, self.height()/332)
        dx, dy = (self.width()-590*scale)/2, (self.height()-332*scale)/2
        fan, ac, _, opened = self.states
        for active, x, y, w, h in (
                (fan, 501, 179, 72, 76), (ac, 460, 42, 100, 102),
                (opened or self.scene != "day" or self.opening(), 186, 29, 258, 148)):
            if active:
                self.update(QRectF(dx+scale*x,dy+scale*y,w*scale,h*scale).toAlignedRect().adjusted(-2,-2,2,2))

    def outside(self, p, scene, t, slide, count):
        p.save()
        p.translate(188, 31)
        if slide:
            p.drawPixmap(0, 0, open_view(scene))
        panes = QPainterPath()
        panes.addRect(1, 1, 123+slide, 138)
        panes.addRect(134+slide, 1, 119-slide, 138)
        # Exclude the hanging plant and chair above the glass.
        mask = QPainterPath()
        mask.addRect(0, 0, 60, 59)
        mask.addRect(210, 130, 44, 11)
        p.setClipPath(panes.subtracted(mask))
        if scene.startswith("rain"):
            for i in range(count*5):
                y = int((i*59 + t*(76+i%4*20)) % 155)
                x = (i*43-y//3) % 256
                p.setPen(QColor(193, 224, 255, 145))
                p.drawLine(x, y, x-2, y+6)
                if not slide and i % 5 == 0:
                    p.fillRect(i*23%250, int((i*47+t*11)%143), 2, 4, QColor(200,232,255,140))
        elif scene == "night":
            for i in range(count):
                a = int(155+95*sin(i*8+t*2))
                p.fillRect((i*71)%249, (i*13)%56, 2, 2, QColor(228,236,255,a))
            for x, y in ((49,85),(58,85),(221,84),(192,103),(149,95)):
                p.fillRect(x,y,3,4,QColor(255,205,100,int(135+90*sin(t+x))))
        elif scene == "fog":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(224,238,247,29))
            for i in range(5):
                p.drawEllipse(int((t*6+i*91)%440)-180, 15+i*23, 180, 38)
        p.restore()
        if slide:
            p.drawPixmap(310+slide,31,background(scene),310,31,13,141)
            p.fillRect(189,32,slide,138,QColor(255,246,203,15))
            p.fillRect(189+slide,32,2,138,QColor("#705443"))
            for i in range(4):
                x = int(220 + (t*37+i*43)%148)
                y = int(125+i*14+4*sin(t*3+i))
                p.fillRect(x,y,14,1,QColor(226,249,255,115))
                p.fillRect(x-5,y+2,6,1,QColor(226,249,255,75))
            for i in range(3):
                x = 204+i*9+round(2*sin(t*4+i))
                y = 58+i*10
                polygon(p,"#769627",(x,y),(x+6,y-3),(x+4,y+3),(x,y+5))

    def render_room(self, scene, t):
        fan, ac, lamp, _ = self.states
        count = {"low": 8, "medium": 16, "high": 27}[self.settings.quality]
        image = QPixmap(background(scene))
        p = QPainter(image)
        self.outside(p, scene, t, round(106*self.opening()), count)
        if fan:
            p.drawPixmap(502,180,rotor(int(t*144)%32))
            p.drawPixmap(502,180,grille())
        # Replace the original indicator and outlet with a closed panel or open vane.
        p.drawPixmap(536, 25, background(scene), 536, 18, 17, 6)
        panel = panel_color(scene)
        polygon(p, "#453539" if ac else panel.darker(126),
                (487,45),(557,38),(565,44),(491,53))
        if not ac:
            p.setPen(panel.darker(170))
            p.drawLine(489, 47, 558, 40)
        if ac:
            p.fillRect(544,26,4,3,QColor("#67ffdd"))
            polygon(p,"#c5d7dc",(488,49),(558,42),(555,46),(491,54))
            for i in range(count):
                step = (i*.37+t*.76)%1
                x = int(494+i*17%55-step*21)
                y = int(51+step*71-(x-490)*.09)
                p.fillRect(x,y,2,7,QColor(156,237,255,int(170*(1-step))))
                p.fillRect(x-2,y+7,2,5,QColor(156,237,255,int(125*(1-step))))
        if not lamp:
            p.drawPixmap(0,100,lamp_off(scene))
        else:
            p.fillRect(image.rect(),QColor(255,187,88,12))
        if scene == "sunny":
            polygon(p,QColor(255,245,173,int(23+6*sin(t))), (230,176),(290,176),(382,332),(280,332))
            for i in range(count):
                p.fillRect(245+i*13%106, 185+int((t*6+i*43)%133),2,2,QColor(255,247,188,172))
        if scene in ("sunset", "sunrise"):
            p.fillRect(image.rect(), QColor(255,148,65,int(10+8*sin(t*.7))))
        p.end()
        return image

    def paintEvent(self, event):
        t = monotonic()-self.started if self.motion else 0
        scale = min(self.width()/590, self.height()/332)
        w, h = 590*scale, 332*scale
        rect = QRectF((self.width()-w)/2, (self.height()-h)/2, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, 13, 13)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform, scale < 1)
        p.setClipPath(path)
        image = self.render_room(self.scene, t)
        if self.previous:
            p.drawPixmap(rect, self.render_room(self.previous,t), QRectF(image.rect()))
            p.setOpacity(min(1., (monotonic()-self.fade)/.4))
        p.drawPixmap(rect, image, QRectF(image.rect()))
        p.end()
