@echo off
REM Build the full Windows installer: OdooCompanionSetup.exe
REM Steps: create venv, install deps, PyInstaller (one-folder), then Inno Setup.
REM
REM Requirements on the build machine:
REM   - Python 3.10+      (https://python.org)
REM   - Inno Setup 6+     (https://jrsoftware.org/isdl.php)  -> provides ISCC.exe

setlocal
cd /d "%~dp0"

echo === Creating virtual environment ===
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat

echo === Installing dependencies ===
python -m pip install --upgrade pip || goto :error
pip install -r requirements.txt || goto :error
pip install pyinstaller || goto :error

echo === Building the app (PyInstaller, one-folder) ===
pyinstaller --noconfirm OdooCompanion.spec || goto :error

echo === Compiling the installer (Inno Setup) ===
set "ISCC=iscc"
where %ISCC% >nul 2>nul
if errorlevel 1 set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" if "%ISCC%"=="iscc" goto :no_iscc
"%ISCC%" installer.iss || goto :error

echo.
echo === Done ===
echo Installer:        dist\OdooCompanionSetup.exe
echo Unpacked app:     dist\OdooCompanion\OdooCompanion.exe
goto :eof

:no_iscc
echo.
echo Inno Setup (ISCC.exe) was not found.
echo Install it from https://jrsoftware.org/isdl.php and re-run this script,
echo or add its folder (usually "C:\Program Files (x86)\Inno Setup 6") to PATH.
exit /b 1

:error
echo.
echo BUILD FAILED. See the messages above.
exit /b 1
