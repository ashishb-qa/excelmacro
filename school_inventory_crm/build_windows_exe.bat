@echo off
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --windowed --name "School Inventory CRM" app.py
echo.
echo Build complete. Open the app from:
echo dist\School Inventory CRM\School Inventory CRM.exe
pause
