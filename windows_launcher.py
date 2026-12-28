"""Windows entry point. Can be started by a newer Python than the GUI supports."""

import json
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSIONS = ("3.12", "3.11", "3.10")
HELP = "https://www.python.org/downloads/release/python-31210/"
PROBE = (
    "import json,platform,struct,sys,sysconfig;"
    "print(json.dumps([sys.executable,platform.python_version(),"
    "struct.calcsize('P')*8,sysconfig.get_platform(),sys.implementation.name,"
    "sys.prefix!=sys.base_prefix]))"
)
CHECK = (
    "import torch, PyQt5.QtWidgets, PyQt5.QtSvg, pyqtgraph, requests, "
    "numpy, pandas, qrcode, sklearn, matplotlib"
)


def compatible(version, bits, arch, impl):
    return (
        ".".join(version.split(".")[:2]) in VERSIONS
        and bits == 64
        and arch.lower() == "win-amd64"
        and impl == "cpython"
    )


def inspect_python(command, env_only=False):
    try:
        result = subprocess.run(
            [str(s) for s in command] + ["-I", "-c", PROBE], capture_output=True, timeout=12
        )
        if result.returncode:
            return None
        exe, version, bits, arch, impl, is_env = json.loads(result.stdout.splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None
    valid = compatible(version, bits, arch, impl) and (not env_only or is_env)
    print(
        "  Python {} ({} bit, {}) {}  {}".format(
            version, bits, arch, "[OK]" if valid else "[skip]", exe
        ),
        flush=True,
    )
    return Path(exe) if valid else None


def find_python():
    # Check explicitly registered runtimes and common paths before the PATH default.
    launcher = shutil.which("py.exe")
    for version in VERSIONS:
        if launcher:
            for tag in ("-" + version + "-64", "-" + version):
                result = inspect_python([launcher, tag])
                if result:
                    return result
        name = "Python" + version.replace(".", "")
        paths = []
        local = os.environ.get("LOCALAPPDATA")
        if local:
            paths += [
                Path(local) / "Programs" / "Python" / name,
                Path(local) / "Python" / ("pythoncore-" + version + "-64"),
            ]
        for key in ("ProgramW6432", "ProgramFiles"):
            if os.environ.get(key):
                paths.append(Path(os.environ[key]) / name)
        for folder in dict.fromkeys(paths):
            candidate = folder / "python.exe"
            if candidate.is_file():
                result = inspect_python([candidate])
                if result:
                    return result
    for candidate in (sys.executable, shutil.which("python.exe")):
        if candidate:
            result = inspect_python([candidate])
            if result:
                return result
    return None


def choose_env(root):
    """Keep incompatible virtual environments intact, even on repeated launches."""
    for name in (".venv", ".venv-smart"):
        exe = root / name / "Scripts" / "python.exe"
        if exe.is_file():
            valid = inspect_python([exe], env_only=True)
            if valid:
                return valid
    base = find_python()
    if not base:
        return None
    folder = root / ".venv"
    if folder.exists():
        print("Keeping .venv unchanged. Using .venv-smart instead.")
        folder = root / ".venv-smart"
    if folder.exists():
        raise RuntimeError(
            "Both environment folders are unusable. Extract this ZIP into a new folder."
        )
    print("Creating", folder.name, "using", base, flush=True)
    subprocess.run([str(base), "-I", "-m", "venv", str(folder)], check=True)
    exe = inspect_python([folder / "Scripts" / "python.exe"], env_only=True)
    if not exe:
        raise RuntimeError(
            "Could not verify the new virtual environment. Check the Python installation."
        )
    return exe


def install_offer():
    winget = shutil.which("winget.exe")
    if winget:
        print("No compatible Python detected. Required: CPython 3.10, 3.11 or 3.12 x64.")
        try:
            answer = input("Install Python 3.12 x64 for this user with WinGet? [Y/N] ")
        except EOFError:
            return False
        if answer.strip().lower() == "y":
            command = [
                winget,
                "install",
                "--id",
                "Python.Python.3.12",
                "--exact",
                "--source",
                "winget",
                "--scope",
                "user",
                "--architecture",
                "x64",
                "--interactive",
            ]
            return subprocess.run(command).returncode == 0
    return False


def run():
    os.chdir(ROOT)
    print("Smart Home AI - checking Python installations", flush=True)
    print(
        "Launcher: Python {} ({} bit)".format(platform.python_version(), struct.calcsize("P") * 8)
    )
    py = choose_env(ROOT)
    if not py and install_offer():
        py = choose_env(ROOT)
    if not py:
        print(
            "Install Python 3.12 x64 (Windows installer 64-bit) or restart this file after installation."
        )
        print(HELP)
        return 1
    exe = str(py)
    print("Using:", exe, flush=True)
    if subprocess.run(
        [exe, "-I", "-c", CHECK], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode:
        print(
            "Installing project packages including PyTorch CPU. Keep this window open.", flush=True
        )
        subprocess.run([exe, "-I", "-m", "pip", "install", "-r", "requirements.txt"], check=True)
        subprocess.run([exe, "-I", "-c", CHECK], check=True)
    flags = sys.argv[1:]
    if "build" in flags:
        subprocess.run([exe, "-I", "-m", "pip", "install", "pyinstaller>=6.12,<7"], check=True)
        return subprocess.call([exe, "build.py"] + (["--phone"] if "--phone" in flags else []))
    return subprocess.call([exe, "phone.py" if "phone" in flags else "main.py"])


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print("Startup error:", error)
        sys.exit(1)
