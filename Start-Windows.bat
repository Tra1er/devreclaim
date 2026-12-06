@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m devreclaim ui
) else (
  python -m devreclaim ui
)
if errorlevel 1 (
  echo DevReclaim needs Python 3.10 or newer: https://www.python.org/downloads/
  pause
)
