@echo off
setlocal
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup-and-Run.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python -m pip install -e ".[dev]"
if errorlevel 1 goto failed
python -m pytest -v
if errorlevel 1 goto failed
python -m ruff check --fix src tests
if errorlevel 1 goto failed
python -m ruff check src tests
if errorlevel 1 goto failed
echo.
echo All tests and lint checks passed.
pause
exit /b 0
:failed
echo.
echo One or more checks failed. Please share the error text.
pause
exit /b 1
