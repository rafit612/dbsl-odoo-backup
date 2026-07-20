@echo off
REM Build Odoo Companion as a standalone Windows .exe.
REM Run this in a Command Prompt on Windows 10/11 with Python 3.10+ installed.

setlocal
cd /d "%~dp0"

echo === Creating virtual environment ===
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat

echo === Installing dependencies ===
python -m pip install --upgrade pip || goto :error
pip install -r requirements.txt || goto :error
pip install pyinstaller || goto :error

echo === Building OdooCompanion.exe ===
pyinstaller --noconfirm OdooCompanion.spec || goto :error

echo.
echo === Done ===
echo Your app is at:  dist\OdooCompanion\OdooCompanion.exe
echo (To run from source instead:  python run.py)
echo (To build the installer wizard instead:  build-installer.bat)
goto :eof

:error
echo.
echo BUILD FAILED. See the messages above.
exit /b 1
