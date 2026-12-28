"""Run this entry point instead of main.py to enable optional LAN pairing."""

import sys
from pathlib import Path

# Initialise Windows numerical runtime libraries before Qt loads its plugins.
if sys.platform == "win32":
    import torch  # noqa: F401

import qrcode
from PyQt5.QtCore import QStandardPaths, Qt
from PyQt5.QtGui import QKeySequence, QPainter, QPixmap
from PyQt5.QtNetwork import QNetworkInterface
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QShortcut,
    QVBoxLayout,
)

from core.controller import Controller
from main import Window, make_app
from services.logger import ActivityLog
from services.phone_link import PhoneLink, lan
from widgets.buttons import Button


def interfaces():
    found = []
    for interface in QNetworkInterface.allInterfaces():
        if not interface.flags() & QNetworkInterface.IsUp:
            continue
        name = interface.humanReadableName()
        for entry in interface.addressEntries():
            ip = entry.ip().toString()
            if entry.ip().toIPv4Address() and lan(ip):
                found.append((name, ip))
    return sorted(found, key=lambda item: not item[0].lower().startswith(("wi-fi", "wlan", "wi")))


def qr_image(url):
    code = qrcode.QRCode(border=4)
    code.add_data(url)
    code.make(fit=True)
    matrix = code.get_matrix()
    scale = max(3, 232 // len(matrix))
    side = len(matrix) * scale
    image = QPixmap(side, side)
    image.fill(Qt.white)
    p = QPainter(image)
    for y, row in enumerate(matrix):
        for x, black in enumerate(row):
            if black:
                p.fillRect(x * scale, y * scale, scale, scale, Qt.black)
    p.end()
    return image


class PairDialog(QDialog):
    def __init__(self, ctrl, parent):
        super().__init__(parent)
        self.link = PhoneLink(ctrl)
        self.setWindowTitle("SmartHomeAI • Kết nối điện thoại")
        self.setMinimumWidth(344)
        self.setMaximumWidth(440)
        box = QVBoxLayout(self)
        box.setContentsMargins(17, 14, 17, 14)
        box.setSpacing(9)
        self.networks = QComboBox()
        self.networks.setStyleSheet("QComboBox,QAbstractItemView{background:#24385a;padding:6px}")
        for name, ip in interfaces():
            self.networks.addItem(f"{name}  ·  {ip}", ip)
        box.addWidget(self.networks)
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        box.addWidget(self.qr)
        self.text = QLabel()
        self.text.setWordWrap(True)
        box.addWidget(self.text)
        self.url = QLineEdit()
        self.url.setReadOnly(True)
        box.addWidget(self.url)
        self.button = Button(ctrl, "Dừng chia sẻ", "phone", "main")
        self.button.clicked.connect(self.toggle)
        box.addWidget(self.button)
        self.networks.currentIndexChanged.connect(self.start)
        self.start()

    def start(self):
        ip = self.networks.currentData()
        if not ip:
            self.text.setText(
                "Chưa có địa chỉ LAN riêng. Hãy kết nối Wi-Fi rồi mở lại run_phone.cmd."
            )
            self.url.hide()
            self.button.hide()
            return
        try:
            url = self.link.start(ip)
        except (OSError, ValueError) as exc:
            self.show_stopped(str(exc))
            return
        self.qr.setPixmap(qr_image(url))
        self.url.setText(url)
        self.url.setCursorPosition(0)
        self.url.show()
        self.text.setText(
            "Dùng camera điện thoại cùng Wi-Fi quét QR. Chỉ dùng mạng riêng tin cậy. "
            "Ai có mã đều có thể xem nhật ký và điều khiển mô phỏng. "
            "Ẩn cửa sổ này vẫn giữ kết nối. Nhấn Ctrl+M để mở lại."
        )
        self.button.setText("Dừng chia sẻ")

    def show_stopped(self, message):
        self.qr.clear()
        self.url.clear()
        self.url.hide()
        self.text.setText(message)
        self.button.setText("Tạo mã QR mới")

    def toggle(self):
        if self.link.server:
            self.link.stop()
            self.show_stopped("Đã dừng kết nối. Mã QR cũ hết hiệu lực.")
        else:
            self.start()


def main():
    app = make_app()
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    log = ActivityLog(data / "activity.sqlite3")
    ctrl = Controller(log)
    win = Window(ctrl)
    win.setWindowTitle("SmartHomeAI • Simulation • Ctrl+M để xem QR")
    win.show()
    pairing = PairDialog(ctrl, win)
    pairing.setAttribute(Qt.WA_QuitOnClose, False)
    shortcut = QShortcut(QKeySequence("Ctrl+M"), win)
    shortcut.activated.connect(pairing.showNormal)
    shortcut.activated.connect(pairing.raise_)
    pairing.show()
    app.aboutToQuit.connect(pairing.link.stop)
    result = app.exec_()
    log.close()
    return result


if __name__ == "__main__":
    sys.exit(main())
