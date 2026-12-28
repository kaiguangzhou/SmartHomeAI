"""Console-free entry point. Keep main.py available for terminal debugging."""

import logging
import logging.handlers
import os
from pathlib import Path
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "logs" / "SmartHomeAI.log"


def configure_logging():
    LOG.parent.mkdir(exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        LOG, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")

    def report(kind, value, tb):
        logging.error("Unhandled exception", exc_info=(kind, value, tb))

    sys.excepthook = report


def launch():
    # Windows may associate .pyw with a different Python than the project uses.
    if sys.platform == "win32":
        for folder in (".venv-smart", ".venv"):
            interpreter = ROOT / folder / "Scripts" / "pythonw.exe"
            if not interpreter.is_file():
                continue
            if Path(sys.executable).resolve() != interpreter.resolve():
                env = os.environ.copy()
                env.pop("PYTHONHOME", None)
                env.pop("PYTHONPATH", None)
                subprocess.Popen([str(interpreter), "-B", str(Path(__file__).resolve())],
                                 cwd=ROOT, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
                return 0
            break

    logging.info("Starting SmartHomeAI with %s", sys.executable)
    from main import main
    from PyQt5.QtCore import qInstallMessageHandler, QtInfoMsg, QtDebugMsg

    def qt_message(kind, context, message):
        if kind not in (QtDebugMsg, QtInfoMsg):
            logging.warning("Qt: %s", message)

    previous = qInstallMessageHandler(qt_message)
    try:
        code = main()
        logging.info("SmartHomeAI exited with code %s", code)
        return code
    finally:
        qInstallMessageHandler(previous)


if __name__ == "__main__":
    try:
        configure_logging()
        sys.exit(launch())
    except Exception:
        logging.error("Startup failed: %s", traceback.format_exc())
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"SmartHomeAI could not start.\n"
                f"Check {LOG} or run run_windows.cmd for diagnostics.", "SmartHomeAI", 16)
        sys.exit(1)
