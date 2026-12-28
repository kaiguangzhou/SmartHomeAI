"""Windows identity shared by the desktop, phone and build entry points."""

import logging
import sys
from pathlib import Path

APP_NAME = "SmartHomeAI"
APP_ID = "HCMUTE.SmartHomeAI.Desktop"
ROOT = Path(__file__).resolve().parent
ICON = ROOT / "assets" / "app_icon.ico"


def set_process_identity():
    """Call before QApplication creates any native windows."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        setter = ctypes.OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID
        setter.argtypes = [ctypes.c_wchar_p]
        setter(APP_ID)
    except (OSError, AttributeError):
        logging.exception("Could not assign Windows AppUserModelID")


def set_application_brand(app):
    from PyQt5.QtGui import QIcon

    app.setApplicationDisplayName(APP_NAME)
    icon = QIcon(str(ICON))
    if not icon.availableSizes():
        logging.warning("Cannot load %s, using original logo", ICON)
        icon = QIcon(str(ROOT / "assets/v2/branding/hcmute_logo.png"))
    app.setWindowIcon(icon)
