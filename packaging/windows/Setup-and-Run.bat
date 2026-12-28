@echo off
setlocal
cd /d "%~dp0..\.."
echo BattleTech Companion - first-time setup
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or newer was not found.
  echo Install Python from https://www.python.org/downloads/windows/
  echo During installation, enable the Python launcher and Add Python to PATH.
  pause
  exit /b 1
)
py -3.11 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 was not found. Install Python 3.11 or newer.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" py -3.11 -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
python -m pip install -e .
if errorlevel 1 goto failed
python -m battletech_companion.app
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Setup or launch failed. Please keep this window open and share the error text.
pause
exit /b 1
