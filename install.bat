@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>nul
if errorlevel 1 (
  echo Python 3.10 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and run this file again.
  if not defined CI pause
  exit /b 1
)
echo Installing...
if exist ".venv\installed" del ".venv\installed"
%PY% -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
".venv\Scripts\python.exe" -c "import numpy, PIL.ImageTk, tkinter" || goto failed
echo ok> ".venv\installed"
echo.
echo Done. Start the game, then open start.bat.
if not defined CI if not defined STARTING pause
exit /b 0
:failed
echo.
echo Installation failed. If the messages above mention a DLL or a long path,
echo move this folder to a short path such as C:\Games\ and try again.
if not defined CI pause
exit /b 1
