@echo off
setlocal
cd /d "%~dp0"
title Make shareable zip - El ayudante Tink Tonk
where py >nul 2>nul
if errorlevel 1 (
  echo  Python 3 is required. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)
echo  [1/2] Installing build tools: pynput, PyInstaller...
py -m pip install --disable-pip-version-check --upgrade pynput pyinstaller
if errorlevel 1 goto fail
echo  [2/2] Building and packaging...
py "%~dp0make_release.py"
if errorlevel 1 goto fail
echo  Send your crew the zip in this folder. They don't need Python.
start "" "%~dp0"
pause
exit /b 0

:fail
echo.
echo  Packaging failed. Scroll up to see the error.
pause
exit /b 1
