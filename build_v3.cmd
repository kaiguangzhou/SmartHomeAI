@echo off
setlocal
cd /d "%~dp0"
set "PYINSTALLER_CONFIG_DIR=%CD%\build\cache"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || exit /b 1
    .venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller || exit /b 1
)
.venv\Scripts\python.exe build.py || exit /b 1
.venv\Scripts\python.exe make_setup.py || exit /b 1
