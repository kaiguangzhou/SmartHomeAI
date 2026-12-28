"""Windows dashboard visual checks. Run from project root with python -m tests.capture_glass."""
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from main import Window, make_app
from core.controller import Controller
from core.sky import VN, scene_for
from core.pixel_room import choose_room
from services.logger import ActivityLog
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt

OUT = Path("docs/PixelRoom")


def capture():
    OUT.mkdir(parents=True, exist_ok=True)
    app = make_app([])
    live = "--live" in sys.argv
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        log = ActivityLog(Path(tmp) / "activity.sqlite3")
        log.put("minutes", "0")
        ctrl = Controller(log)
        ctrl.prefer("motion", False)
        c = ctrl.climate
        w = Window(ctrl)
        if not live or "--hidden" in sys.argv:
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.setWindowFlag(Qt.FramelessWindowHint)
        w.resize(1192, 668)
        w.show()
        try:
            def wait(condition):
                deadline = time.monotonic() + 65
                while not condition():
                    if time.monotonic() > deadline:
                        raise TimeoutError(c.message)
                    QTest.qWait(40)
            wait(lambda: c.report or c.failed or c.model_error)
            assert c.report, c.message
            if live:
                c.refresh()
                wait(lambda: not c.busy)
                print(c.api_state, c.detail, w.theme, len(c.frame), bool(c.prediction),
                      c.weather.get("sky", {}), flush=True)
            dash = w.desktop.pages.dashboard
            scale = round(w.devicePixelRatioF()*100)
            print(app.platformName(), scale, flush=True)

            def shot(name, width, height):
                w.resize(width, height)
                QTest.qWait(130)
                assert w.grab().save(str(OUT / f"{name}_{width}_{scale}.png"))
                if not w.phone:
                    dash.views.setCurrentWidget(dash.trends)
                    QTest.qWait(40)
                    if name == "rain":
                        w.grab().save(str(OUT / f"trends_{scale}.png"))
                    grid = dash.grid.cards
                    for i, chart in enumerate(dash.trends.charts):
                        card = grid[1 + i * 2]
                        delta = chart.mapTo(w, chart.rect().topLeft()).y()-card.mapTo(w, card.rect().topLeft()).y()
                        print(name, w.width(), card.width(), card.height(), delta, chart.height()-card.height())
                        assert abs(delta) <= 1 and abs(chart.height()-card.height()) <= 1
                    dash.views.setCurrentWidget(dash.room)
                    QTest.qWait(40)
                    assert (w.width(), w.height()) == (width, height)
                    assert w.desktop.pages.widget(0).verticalScrollBar().maximum() == 0
            if live:
                shot("live", 1366, 768)
                shot("live", 390, 844)
            else:
                # Only the backdrop and room receive test scenes.
                # The widgets retain the bundled history and real model replay.
                ctrl.timer.stop()
                ctrl.manager.set_all(True)
                ctrl.manager.set_all(False)
                for name, hour, code, width, height in (
                        ("rain", 21, 63, 1192, 668), ("day", 12, 0, 1366, 768),
                        ("noon_rain", 12, 65, 1366, 768), ("sunset", 17, 0, 1920, 1080), ("drizzle", 12, 51, 390, 844)):
                    now = datetime(2026, 1, 1, hour, tzinfo=VN)
                    scene = scene_for({"current":{"Timestamp":now.isoformat(), "WeatherCode":code}}, now)
                    room = choose_room({"current":{"Timestamp":now.isoformat(),"WeatherCode":code}},now)
                    with patch("widgets.glass_card.scene_for", return_value=scene), \
                            patch("widgets.pixel_room.choose_room", return_value=room):
                        ctrl.tick.emit(now)
                        w.select_sky(now)
                        dash.room.canvas.sync(now)
                        dash.room.update_title()
                        shot(name, width, height)
                        if name == "rain":
                            ctrl.manager.set_all(True)
                            shot("on", width, height)
                            ctrl.manager.set_all(False)
                ctrl.room.save("language", "vi")
                ctrl.room.save("scene", "night")
                ctrl.manager.set_device(3, True)
                shot("mobile",390,844)
                ctrl.navigate(5)
                QTest.qWait(100)
                w.grab().save(str(OUT / f"settings_{scale}.png"))
                ctrl.navigate(0)
                w.resize(1366,768)
                ctrl.room.save("scene","rain_night")
                ctrl.manager.set_all(True)
                ctrl.prefer("motion", True)
                QTest.qWait(750)
                canvas = dash.room.canvas
                canvas.render_room("rain_night",.4).save(str(OUT/"active.png"))
                ctrl.manager.set_device(3,False)
                canvas.render_room("night",.4).save(str(OUT/"unlit.png"))
                if "--bench" in sys.argv:
                    import ctypes
                    class Memory(ctypes.Structure):
                        _fields_ = [("cb",ctypes.c_ulong),("faults",ctypes.c_ulong),
                                    ("peak",ctypes.c_size_t),("working",ctypes.c_size_t),
                                    ("rest",ctypes.c_size_t*6)]
                    for quality in ("low", "medium", "high"):
                        ctrl.room.save("quality",quality)
                        memory = Memory()
                        assert canvas.timer.isActive()
                        start, cpu = time.monotonic(), time.process_time()
                        QTest.qWait(3000)
                        usage = (time.process_time()-cpu)/(time.monotonic()-start)
                        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                                ctypes.c_void_p(-1), ctypes.byref(memory),
                                ctypes.sizeof(memory)):
                            raise ctypes.WinError()
                        print(quality, round(usage*100,1), "percent of a core",
                              round(memory.working/2**20,1), "MiB",flush=True)
        finally:
            w.close()
            ctrl.timer.stop()
            log.close()


if __name__ == "__main__":
    capture()
