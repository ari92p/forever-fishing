@echo off
rem Starts the Forever Fishing window (no console window).
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Not set up yet - run setup_win.bat first.
  pause & exit /b 1
)
start "" .venv\Scripts\pythonw.exe panel_win.py
