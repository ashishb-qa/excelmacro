@echo off
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --windowed --name "EduSync" app.py
echo.
echo Build complete. Open the app from:
echo dist\EduSync\EduSync.exe
pause
