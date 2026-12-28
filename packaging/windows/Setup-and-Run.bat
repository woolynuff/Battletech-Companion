@echo off
setlocal
cd /d "%~dp0..\.."
echo BattleTech Companion - first-time setup
echo.

rem Prefer the Windows Python Launcher, which selects the newest installed Python 3.
set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=py -3"
)

rem Fall back to a Python executable already available on PATH.
if not defined PYTHON_CMD (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=python"
  )
)

if not defined PYTHON_CMD (
  echo A compatible Python 3.11 or newer installation was not found.
  echo Install Python 3.11 or newer from:
  echo https://www.python.org/downloads/windows/
  echo During installation, enable the Python Launcher and Add Python to PATH.
  echo Then close this window and run Setup-and-Run.bat again.
  pause
  exit /b 1
)

echo Using Python:
%PYTHON_CMD% --version
if not exist ".venv\Scripts\python.exe" %PYTHON_CMD% -m venv .venv
if errorlevel 1 goto failed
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
