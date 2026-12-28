"""Onedir packages avoid extracting PyTorch at every launch."""

import argparse
from filecmp import cmp
import ssl
import subprocess
import sys
from pathlib import Path

from branding import ICON


def prune_release(folder):
    """Remove Torch compiler tools and identical DLL copies from the Windows bundle."""
    torch = folder / "_internal" / "torch"
    bin_dir = torch / "bin"
    (bin_dir / "protoc.exe").unlink(missing_ok=True)
    for copy in bin_dir.glob("*.dll"):
        runtime = torch / "lib" / copy.name
        if runtime.is_file() and cmp(copy, runtime, shallow=False):
            copy.unlink()


def build():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", action="store_true", help="Build app with optional LAN control")
    parser.add_argument("--distpath", default="dist", help="Output directory for the staged build")
    parser.add_argument("--workpath", default="build", help="Temporary PyInstaller work directory")
    options = parser.parse_args()
    root = Path(__file__).resolve().parent
    name = "SmartHomeAI_Phone" if options.phone else "SmartHomeAI"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--distpath", options.distpath,
        "--workpath", options.workpath,
        "--specpath", options.workpath,
        "--name",
        name,
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "IPython",
        "--collect-data",
        "pyqtgraph",
        "--hidden-import",
        "torch._dynamo",
    ]
    for source, destination in (
        ("SmartControl.html", "."),
        ("assets", "assets"),
        ("ui/styles.qss", "ui"),
        ("data/weather.sqlite3", "data"),
        ("models/hcm", "models/hcm"),
        ("models/assistant_nlp.joblib", "models"),
    ):
        args.extend(["--add-data", f"{root / source}:{destination}"])
    # pyqtgraph imports some optional Qt modules when they are installed.
    # The app uses Qt Widgets, Qt SVG and software-rendered plots.
    for module in ("QtQuick", "QtQuickWidgets", "QtQml", "QtMultimedia",
                   "QtMultimediaWidgets", "QtWebEngineWidgets", "QtWebKitWidgets"):
        args.extend(["--exclude-module", "PyQt5." + module])
    # Some managed Python runtimes require a supplementary CA denylist
    # next to ssl.py. Preserve that runtime policy in the frozen interpreter.
    for policy in Path(ssl.__file__).parent.glob("*-rejected-cas.pem"):
        args.extend(["--add-data", f"{policy}:."])

    if sys.platform == "win32":
        args.extend(["--icon", str(ICON), "--hidden-import", "PyQt5.QtSvg"])
    entry = root / ("phone.py" if options.phone else "main.py")
    subprocess.run(args + [str(entry)], cwd=root, check=True)
    if sys.platform == "win32":
        prune_release(root / options.distpath / name)


if __name__ == "__main__":
    build()
