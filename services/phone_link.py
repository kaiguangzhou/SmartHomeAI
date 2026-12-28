"""Local phone control. Only the Qt thread touches DeviceManager and SQLite."""

import hmac
import ipaddress
import json
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Empty, Queue

from PyQt5.QtCore import QObject, Qt, pyqtSignal, pyqtSlot

NETWORKS = tuple(map(ipaddress.ip_network, ["192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12"]))


def lan(address):
    ip = ipaddress.ip_address(address)
    return any(ip in network for network in NETWORKS)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def log_message(self, *args):
        pass  # do not log request details or pairing data

    def reply(self, status, data=b"", mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get("Host") == self.server.host_and_port

    def do_GET(self):
        if not self.valid_host() or self.path != "/":
            return self.reply(404)
        self.reply(200, self.server.page, "text/html; charset=utf-8")

    def do_POST(self):
        token = self.headers.get("X-Session", "").encode("utf-8")
        origin = self.headers.get("Origin")
        if (
            not self.valid_host()
            or self.path != "/api"
            or (origin and origin != "http://" + self.server.host_and_port)
            or not hmac.compare_digest(token, self.server.key.encode())
        ):
            # Avoid a Windows TCP reset when closing with unread POST bytes.
            # Never parse or dispatch a rejected request.
            length = self.headers.get("Content-Length", "")
            if length.isascii() and length.isdigit() and len(length) <= 4 and int(length) <= 1024:
                self.rfile.read(int(length))
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < size <= 1024:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, RecursionError):
            return self.reply(400)
        response = Queue(maxsize=1)
        self.server.dispatch.emit(self.server, data, response)
        try:
            code, payload = response.get(timeout=3)
        except Empty:
            return self.reply(503)
        self.reply(code, json.dumps(payload).encode("utf-8"))


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def verify_request(self, request, address):
        return lan(address[0]) or address[0] == "127.0.0.1"


class PhoneLink(QObject):
    dispatch = pyqtSignal(object, object, object)

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.server = None
        self.dispatch.connect(self.process, Qt.QueuedConnection)
        source = (Path(__file__).resolve().parents[1] / "SmartControl.html").read_bytes()
        self.page = source.replace(b"const paired=false;", b"const paired=true;", 1)

    def start(self, address):
        if address != "127.0.0.1" and not lan(address):
            raise ValueError("Chọn IPv4 trong mạng LAN riêng.")
        self.stop()
        s = LocalServer((address, 0), Handler)
        s.host_and_port = f"{address}:{s.server_port}"
        s.key = secrets.token_urlsafe(18)
        s.page, s.dispatch = self.page, self.dispatch
        self.server = s
        threading.Thread(target=s.serve_forever, args=(0.08,), daemon=True).start()
        return f"http://{s.host_and_port}/#{s.key}"

    def stop(self):
        if self.server:
            old, self.server = self.server, None
            old.shutdown()
            old.server_close()

    @pyqtSlot(object, object, object)
    def process(self, source, data, response):
        if source is not self.server:
            response.put((403, {}))
            return
        m = self.ctrl.manager
        action, idx, enabled = data.get("action"), data.get("id"), data.get("on")
        try:
            if action in ("set", "rename") and (type(idx) is not int or idx not in m.devices):
                raise ValueError()
            if action in ("set", "all") and type(enabled) is not bool:
                raise ValueError()
            if action == "set":
                m.set_device(idx, enabled)
            elif action == "all":
                m.set_all(enabled)
            elif action == "rename" and isinstance(data.get("name"), str):
                data["name"].encode("utf-8")
                m.rename(idx, data["name"])
            elif action != "state":
                raise ValueError()
            devices = [dict(id=d.id, name=d.name, on=d.enabled) for d in m.devices.values()]
            events = [
                dict(
                    id=e.device_id,
                    name=e.name,
                    on=e.enabled,
                    time=e.time.isoformat(timespec="milliseconds"),
                )
                for e in m.log.recent(100)
            ]
            from core.climate import age, stamp

            c = self.ctrl.climate
            row = c.source_row

            def weather_line(values, field):
                if (
                    values is None
                    or values.get("Temperature") is None
                    or values.get("Humidity") is None
                ):
                    return "—"
                return f"{stamp(values[field], '%d/%m/%y %H:%M')} ICT   ·   {values['Temperature']:.1f}°C   ·   {values['Humidity']:.1f}%"

            prediction = c.prediction
            live = (
                prediction
                and c.source_label == "Current weather"
                and age(prediction["target_time"]) < 0
            )
            summary = dict(
                city=c.city[0],
                label=c.source_label,
                current=weather_line(row, "Timestamp"),
                forecast=(
                    ("LSTM +1h " if live else "LSTM replay ")
                    + weather_line(prediction, "target_time")
                )
                if prediction
                else "LSTM unavailable",
            )
            response.put((200, {"devices": devices, "log": events, "climate": summary}))
        except ValueError:
            response.put((422, {}))
        except sqlite3.Error:
            response.put((503, {}))
