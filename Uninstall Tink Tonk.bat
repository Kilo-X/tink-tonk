@echo off
setlocal
title El ayudante Tink Tonk - uninstaller
taskkill /im TinkTonk.exe /f >nul 2>nul
taskkill /im KEYFRAME.exe /f >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { foreach ($n in @('El ayudante Tink Tonk.lnk', 'KEYFRAME.lnk')) { Remove-Item -LiteralPath (Join-Path $dir $n) -ErrorAction SilentlyContinue } }"
if exist "%LOCALAPPDATA%\Programs\TinkTonk" rmdir /s /q "%LOCALAPPDATA%\Programs\TinkTonk"
if exist "%LOCALAPPDATA%\Programs\KEYFRAME" rmdir /s /q "%LOCALAPPDATA%\Programs\KEYFRAME"
echo.
echo  El ayudante Tink Tonk was removed.
echo  Your saved macros are still in %APPDATA%\TinkTonk - delete that folder too if you want them gone.
echo.
pause
