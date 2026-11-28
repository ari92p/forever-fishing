@echo off
rem One-time setup on Windows: Python environment + audio helper. Needs Python 3.10+ (python.org, tick "Add to PATH").
cd /d "%~dp0"
where py >nul 2>nul && (set PYCMD=py -3) || (set PYCMD=python)
%PYCMD% --version >nul 2>nul
if errorlevel 1 (
  echo Python 3 was not found. Install it from https://www.python.org/downloads/ and run this file again.
  pause & exit /b 1
)
if not exist .venv\Scripts\python.exe (
  %PYCMD% -m venv .venv || (pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt || (pause & exit /b 1)
.venv\Scripts\python.exe -c "import tkinter" 2>nul || (echo tkinter is missing - reinstall Python with the "tcl/tk and IDLE" option. & pause & exit /b 1)
call build_win.bat || (pause & exit /b 1)
echo.
echo Done. Start the app with start_win.bat
pause
