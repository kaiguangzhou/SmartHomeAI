@echo off
setlocal
cd /d "%~dp0"
if not exist "windows_launcher.py" goto unpack
if not exist "main.py" goto unpack
set "PYTHONHOME="
set "PYTHONPATH="
for %%P in (".venv-smart\Scripts\python.exe" ".venv\Scripts\python.exe") do (
    if exist "%%~P" (
        "%%~P" -I -c "import sys;sys.exit(int(sys.version_info[:2] < (3,8)))" >nul 2>&1
        if not errorlevel 1 (
            set "BOOT=%%~P"
            goto local
        )
    )
)
py -3 -I -c "import sys;sys.exit(int(sys.version_info[:2] < (3,8)))" >nul 2>&1
if not errorlevel 1 goto launcher
for %%V in (312 311 310) do (
    for %%P in ("%LocalAppData%\Programs\Python\Python%%V\python.exe" "%ProgramFiles%\Python%%V\python.exe") do (
        if exist "%%~P" (
            set "BOOT=%%~P"
            goto local
        )
    )
)
python -I -c "import sys;sys.exit(int(sys.version_info[:2] < (3,8)))" >nul 2>&1
if errorlevel 1 goto missing
set "BOOT=python"
:local
"%BOOT%" -I windows_launcher.py %*
goto done
:launcher
py -3 -I windows_launcher.py %*
:done
if not "%errorlevel%"=="0" goto fail
exit /b 0
:unpack
echo Extract the entire SmartHomeAI_Windows.zip first. Keep all files together.
goto fail
:missing
echo Install Python 3.12 x64 from https://www.python.org/downloads/release/python-31210/
echo Select Windows installer 64-bit. After installation, run this file again.
:fail
echo Please copy the error lines above if you need help.
pause
exit /b 1
