@echo off
setlocal
cd /d "%~dp0"
call run_windows.cmd build %*
if errorlevel 1 exit /b 1
echo Build complete. Keep the entire folder under dist.
pause
