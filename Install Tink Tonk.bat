@echo off
setlocal
cd /d "%~dp0"
title El ayudante Tink Tonk - installer
echo.
echo  El ayudante Tink Tonk - installer
echo  ---------------------------------
where py >nul 2>nul
if errorlevel 1 (
  echo  Python 3 is required. Install it from https://www.python.org/downloads/
  echo  and check "Add python.exe to PATH" on the first screen.
  goto fail
)

echo  [1/4] Installing build tools: pynput, PyInstaller...
py -m pip install --disable-pip-version-check --upgrade pynput pyinstaller
if errorlevel 1 goto fail

echo  [2/4] Building TinkTonk.exe - this takes a minute...
py -m PyInstaller --noconfirm --clean --windowed --name TinkTonk ^
  --icon "%~dp0keyframe.ico" --add-data "%~dp0keyframe.ico;." ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
  --distpath "%~dp0build\dist" --workpath "%~dp0build\work" --specpath "%~dp0build" ^
  "%~dp0keyframe.py"
if errorlevel 1 goto fail

set "DEST=%LOCALAPPDATA%\Programs\TinkTonk"
echo  [3/4] Installing to %DEST%
taskkill /im TinkTonk.exe /f >nul 2>nul
taskkill /im KEYFRAME.exe /f >nul 2>nul
if exist "%DEST%" rmdir /s /q "%DEST%"
xcopy "%~dp0build\dist\TinkTonk" "%DEST%\" /e /i /q /y >nul
if errorlevel 1 goto fail
rem Remove the old KEYFRAME install from v1.0 / v1.1 (your macros are kept and moved over)
if exist "%LOCALAPPDATA%\Programs\KEYFRAME" rmdir /s /q "%LOCALAPPDATA%\Programs\KEYFRAME"

echo  [4/4] Creating desktop and Start menu shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { Remove-Item -LiteralPath (Join-Path $dir 'KEYFRAME.lnk') -ErrorAction SilentlyContinue; $s = $w.CreateShortcut((Join-Path $dir 'El ayudante Tink Tonk.lnk')); $s.TargetPath = '%DEST%\TinkTonk.exe'; $s.WorkingDirectory = '%DEST%'; $s.IconLocation = '%DEST%\TinkTonk.exe,0'; $s.Description = 'El ayudante Tink Tonk - macro tool'; $s.Save() }"
if errorlevel 1 goto fail

rmdir /s /q "%~dp0build" >nul 2>nul
echo.
echo  Done. El ayudante Tink Tonk is on your desktop and in the Start menu.
echo  Your macros are saved in %APPDATA%\TinkTonk
echo.
start "" "%DEST%\TinkTonk.exe"
pause
exit /b 0

:fail
echo.
echo  Install failed. Scroll up to see the error.
pause
exit /b 1
