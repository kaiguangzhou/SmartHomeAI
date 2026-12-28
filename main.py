"""Smart Home AI • Python 3 / Qt Widgets. No hardware is accessed."""

import sqlite3
import sys
from pathlib import Path

# Initialise Windows numerical runtime libraries before Qt loads its plugins.
if sys.platform == "win32":
    import torch  # noqa: F401

from PyQt5.QtCore import QRect, QSize, QStandardPaths, Qt, pyqtProperty
from PyQt5.QtGui import QGuiApplication, QPainter

from branding import APP_NAME, set_application_brand, set_process_identity
from PyQt5.QtWidgets import QApplication, QMessageBox, QScrollArea, QVBoxLayout, QWidget

from core.controller import Controller
from services.logger import ActivityLog
from ui.desktop_ui import DesktopUI
from ui.mobile_ui import MobileUI
from ui.pages import RenameDialog
from widgets.drawing import animate, color, install_fonts
from widgets.glass_card import Backdrop
from widgets.theme import stylesheet


class Curtain(QWidget):
    """A short painted fade avoids nesting opacity effects with card shadows."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._alpha = 1.0
        self.fade = animate(self, b"alpha", 245)
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(self.hide)
        self.hide()

    @pyqtProperty(float)
    def alpha(self):
        return self._alpha

    @alpha.setter
    def alpha(self, value):
        self._alpha = value
        self.update()

    def reveal(self):
        self.fade.stop()
        self.setGeometry(self.parent().rect())
        self.raise_()
        self.show()
        self.fade.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), color("#0c1531", self.alpha))
        p.end()


class Window(Backdrop):
    BREAKPOINT = 920

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.setup_sky()
        self.setWindowTitle(APP_NAME + "  •  Simulation")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(320, 435)
        self.desktop_size = QSize(1440, 900)
        self.phone = None
        self.desktop_preview = False
        self._desktop = None
        self._mobile = None
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.frame = QScrollArea()
        self.frame.setWidgetResizable(True)
        self.frame.viewport().setAutoFillBackground(False)
        self.outer.addWidget(self.frame)
        self.frame.hide()
        self.curtain = Curtain(self)
        self.started = False
        self.manual = False
        ctrl.requestMode.connect(self.change_mode)
        ctrl.requestRename.connect(self.rename)
        ctrl.manager.error.connect(self.report_error)
        self._fit(self.desktop_size)
        self.reflow()
        from ui.palette import PaletteBinding
        self.palette_binding = PaletteBinding(self)

    @property
    def desktop(self):
        if self._desktop is None:
            self._desktop = DesktopUI(self.ctrl)
            self._desktop.setMinimumSize(self.BREAKPOINT,560)
            self.frame.setWidget(self._desktop)
            self._desktop.setAutoFillBackground(False)
            if hasattr(self,"palette_binding"):
                self.palette_binding.refresh()
        return self._desktop

    @property
    def mobile(self):
        if self._mobile is None:
            self._mobile = MobileUI(self.ctrl)
            self._mobile.hide()
            self.outer.addWidget(self._mobile)
            if hasattr(self,"palette_binding"):
                self.palette_binding.refresh()
        return self._mobile

    def _fit(self, size):
        screen = self.screen() or QApplication.primaryScreen()
        available = screen.availableGeometry()
        width = min(size.width(), available.width())
        height = min(size.height(), available.height() - 45)
        frame = QRect(0, 0, width, height)
        frame.moveCenter(available.center())
        self.setGeometry(frame)

    def showEvent(self, event):
        self.select_sky()
        if not self.started:
            self.started = True
            if self.ctrl.motion:
                self.curtain.reveal()

    def resizeEvent(self, event):
        self.reflow()
        if self.curtain.isVisible():
            self.curtain.setGeometry(self.rect())

    def reflow(self):
        if self.width() >= self.BREAKPOINT:
            self.desktop_preview = False
        phone = self.width() < self.BREAKPOINT and not self.desktop_preview
        if phone != self.phone:
            self.phone = phone
            self.frame.setVisible(not phone)
            if phone or self._mobile is not None:
                self.mobile.setVisible(phone)
            if self.started and self.ctrl.motion and not self.manual:
                self.curtain.reveal()
        shell = self.mobile if phone else self.desktop
        shell.adapt(self.width(), self.height())

    def change_mode(self, phone):
        if self.phone == phone or self.manual:
            return
        self.manual = True
        if phone:
            self.desktop_size = self.size()
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        if phone:
            self.desktop_preview = False
            self._fit(QSize(390, 844))
        else:
            self._fit(self.desktop_size)
            # If a screen has fewer than 920 logical pixels, let it scroll.
            self.desktop_preview = self.width() < self.BREAKPOINT
        self.reflow()
        if self.ctrl.motion:
            self.curtain.reveal()
        self.manual = False

    def closeEvent(self, event):
        self.frames.stop()
        self.ctrl.climate.timer.stop()
        self.ctrl.climate.freshness.stop()
        self.ctrl.climate.tasks.stop()
        super().closeEvent(event)

    def rename(self, device_id):
        dialog = RenameDialog(self.ctrl, device_id, self)
        dialog.exec_()
        dialog.deleteLater()

    def report_error(self, message):
        QMessageBox.warning(self, "Could not save changes", message)


def make_app(args=None):
    set_process_identity()
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args if args is not None else sys.argv)
    app.setStyle("Fusion")
    app.setOrganizationName("SmartControl")
    app.setApplicationName(APP_NAME)
    install_fonts(app)
    app.setStyleSheet(stylesheet())
    set_application_brand(app)
    return app


def main():
    app = make_app()
    if "--verify-package" in sys.argv:
        from datetime import datetime
        from tempfile import TemporaryDirectory
        from ai.pipeline import predict, train
        from core.sky import VN
        from services.data_collector import read_frame
        from core.climate import ROOT, CITIES
        from core.pixel_room import ROOMS
        from widgets.room_sprites import background
        log = ActivityLog(":memory:")
        ctrl = Controller(log)
        window = Window(ctrl)
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        if any(background(scene).isNull() for scene in ROOMS) or app.windowIcon().isNull():
            return 2
        frame = read_frame(ROOT/"data/weather.sqlite3",*CITIES[0][1:])
        prediction = predict(frame,ROOT/"models/hcm")
        with TemporaryDirectory() as folder:
            report = train(frame, Path(folder), epochs=1)
            if not report["metrics"]:
                return 4
        now = datetime.now(VN)
        ctrl.assistant.reply("Hôm nay mệt quá", now)
        ctrl.assistant.reply("Ừ, bật giúp tôi", now)
        if not ctrl.assistant.intent_model.model or tuple(
                device.enabled for device in ctrl.manager.devices.values()
        ) != tuple(ctrl.scenes.presets[2]):
            return 5
        for page in (8,9,10,0):
            ctrl.navigate(page)
            app.processEvents()
        window.close()
        log.close()
        return 0 if "Temperature" in prediction else 3
    path = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    try:
        log = ActivityLog(path / "activity.sqlite3")
    except (OSError, sqlite3.Error) as exc:
        QMessageBox.critical(None, "Cannot open activity database", str(exc))
        return 1
    ctrl = Controller(log)
    window = Window(ctrl)
    from PyQt5.QtWidgets import QShortcut
    from PyQt5.QtGui import QKeySequence
    def pair():
        from phone import PairDialog
        if not hasattr(window,"pairing"):
            window.pairing = PairDialog(ctrl,window)
            app.aboutToQuit.connect(window.pairing.link.stop)
        window.pairing.showNormal()
        window.pairing.raise_()
    QShortcut(QKeySequence("Ctrl+M"),window).activated.connect(pair)
    window.show()
    result = app.exec_()
    log.close()
    return result


if __name__ == "__main__":
    sys.exit(main())
