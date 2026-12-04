@echo off
rem Developer launcher: runs keyframe.py directly without building the .exe
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3 is required. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)
py -m pip install --disable-pip-version-check --quiet pynput
if errorlevel 1 (
  echo Could not install pynput. Check your internet connection.
  pause
  exit /b 1
)
py keyframe.py
if errorlevel 1 pause
