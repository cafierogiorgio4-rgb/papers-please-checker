@echo off
cd /d "%~dp0"
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo Serve Python 3.12 a 64 bit: https://www.python.org/downloads/
  pause
  exit /b 1
)
py -3.12 -m venv .venv
if errorlevel 1 goto errore
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto errore
echo.
echo Installazione completata. Ora apri avvia.bat
pause
exit /b 0
:errore
echo.
echo Installazione non riuscita: leggi l'errore qui sopra.
pause
exit /b 1
