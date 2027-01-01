@echo off
cd /d "%~dp0"
if not exist ".venv\installed" (
  echo First start: installing what the program needs. This happens only once.
  set "STARTING=1"
  call "%~dp0install.bat" || exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" main.py
