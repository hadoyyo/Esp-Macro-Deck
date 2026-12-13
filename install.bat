@echo off
setlocal
cd /d "%~dp0"
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.12 is required. Download it from https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist .venv py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo Installation failed. Check the internet connection and try again.
  pause
  exit /b 1
)
start "" /d "%~dp0pc" "%~dp0.venv\Scripts\pythonw.exe" -m deck
