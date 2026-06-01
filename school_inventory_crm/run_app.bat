@echo off
setlocal
cd /d "%~dp0"
python app.py
if errorlevel 1 (
  echo.
  echo Could not start the app. Please install Python 3.11 or newer.
  pause
)
