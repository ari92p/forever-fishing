@echo off
setlocal
cd /d "%~dp0"
if exist "dist\ForeverFishing\ForeverFishing.exe" (
  start "" "dist\ForeverFishing\ForeverFishing.exe"
  exit /b 0
)
if exist ".venv\Scripts\python.exe" goto dependencies
where py >nul 2>nul
if errorlevel 1 (
  echo Fuer den Quellcode-Start wird Python 3.11 oder 3.12 mit Tk benoetigt.
  echo Python fehlt. Der fertige EXE-Build benoetigt kein Python.
  pause
  exit /b 1
)
py -3.12 -m venv .venv 2>nul
if errorlevel 1 py -3.11 -m venv .venv
if errorlevel 1 goto failed
:dependencies
if exist ".venv\fishing-ready" goto launch
".venv\Scripts\python.exe" -m pip install -r requirements-windows.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import tkinter,cv2,numpy,mss,PIL"
if errorlevel 1 goto failed
type nul > ".venv\fishing-ready"
:launch
".venv\Scripts\pythonw.exe" run.py
exit /b 0
:failed
echo Einrichtung fehlgeschlagen. Fehler siehe oben.
pause
exit /b 1
