"""One scene source for the room and the application chrome."""
from PyQt5.QtCore import QObject, QPropertyAnimation, Qt
from PyQt5.QtWidgets import QLabel, QGraphicsOpacityEffect, QComboBox, QLineEdit, QTableWidget, QWidget
from widgets.buttons import Button
from widgets.theme import ThemeManager, stylesheet
from widgets.chart_widget import Chart


class PaletteBinding(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.w = window
        self.dashboard = (window._desktop or window._mobile).pages.dashboard
        self.key = None
        ctrl = window.ctrl
        self.cover = QLabel(window)
        self.cover.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.cover.hide()
        effect = QGraphicsOpacityEffect(self.cover)
        self.cover.setGraphicsEffect(effect)
        self.fade = QPropertyAnimation(effect,b"opacity",self)
        self.fade.setDuration(400)
        self.fade.setStartValue(1.)
        self.fade.setEndValue(0.)
        self.fade.finished.connect(self.cover.hide)
        self.fade.finished.connect(self.cover.clear)
        ctrl.room.changed.connect(self.sync)
        ctrl.climate.changed.connect(self.sync)
        ctrl.climate.locationChanged.connect(self.sync)
        ctrl.tick.connect(self.sync)
        self.sync()

    def refresh(self):
        self.key = None
        self.sync()

    @staticmethod
    def translate_property(widget, name):
        current = widget.property(name)
        original = widget.property("original_" + name) if current == widget.property("translated_" + name) else current
        if original in ThemeManager.translations:
            translated = ThemeManager.translate(original)
            widget.setProperty("original_" + name, original)
            widget.setProperty("translated_" + name, translated)
            if current != translated:
                widget.setProperty(name, translated)

    def sync(self,*args):
        pref = self.w.ctrl.room
        scene = self.dashboard.room.canvas.scene
        key = (scene,pref.language)
        if key == self.key:
            return
        self.fade.stop()
        self.cover.hide()
        transition = self.key and self.key[0]!=scene and self.w.isVisible() and self.w.ctrl.motion and pref.animation=="on"
        if transition:
            self.cover.setGeometry(self.w.rect())
            self.cover.setPixmap(self.w.grab())
        self.key = key
        ThemeManager.language = pref.language
        p = ThemeManager.current = ThemeManager.palettes[scene]
        if self.w.styleSheet() != stylesheet():
            self.w.setStyleSheet(stylesheet())
        views = [s.pages.dashboard for s in (self.w._desktop,self.w._mobile) if s is not None]
        for label in self.w.findChildren(QLabel):
            if label.property("tone"):
                label.setStyleSheet("color:"+ThemeManager.resolve(label.property("tone")))
            self.translate_property(label, "text")
        for widget in self.w.findChildren(QWidget):
            if widget.toolTip():
                self.translate_property(widget, "toolTip")
            if isinstance(widget, Button):
                self.translate_property(widget, "text")
                self.translate_property(widget, "accessibleName")
            if isinstance(widget, QLineEdit):
                self.translate_property(widget, "placeholderText")
            if isinstance(widget, QComboBox) and widget.property("translateItems"):
                items = widget.property("translateItems")
                for index, title in enumerate(items):
                    widget.setItemText(index, ThemeManager.translate(title))
            if isinstance(widget, QTableWidget):
                for index in range(widget.columnCount()):
                    item = widget.horizontalHeaderItem(index)
                    if item:
                        title = item.data(Qt.UserRole) or item.text()
                        item.setData(Qt.UserRole, title)
                        item.setText(ThemeManager.translate(title))
        for chart in self.w.findChildren(Chart):
            chart.recolor(p)
        for view in views:
            view.trends.choice.setItemText(0,pref.tr_text("Temperature","Nhiệt độ"))
            view.trends.choice.setItemText(1,pref.tr_text("Humidity","Độ ẩm"))
            for i,title in enumerate(pref.tr_text(["24 hours","72 hours","7 days","30 days"],["24 giờ","72 giờ","7 ngày","30 ngày"])):
                view.trends.range.setItemText(i,title)
        for view in views:
            view.weather.credit.setText(f'<a style="color:{p.accent};text-decoration:none" href="https://open-meteo.com/">Open-Meteo ↗</a>')
            view.chat.render()
        self.w.update()
        if transition:
            from time import monotonic
            for view in views:
                if view.room.canvas.previous:
                    view.room.canvas.fade = monotonic()
            self.cover.raise_()
            self.cover.show()
            self.fade.start()
