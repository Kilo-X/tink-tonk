"""
Builds TinkTonk.exe and packages a zip your crew can use without Python.

Run it with "Make shareable zip.bat" (or: py make_release.py).
Output: "El ayudante Tink Tonk vX.Y.Z.zip" next to this file, plus a .sha256.txt
fingerprint people can use to check their download matches yours.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "El ayudante Tink Tonk"

START_HERE = """El ayudante Tink Tonk  v{ver}
==============================
A macro tool for the crew: build keyboard + mouse macros, give each one a
hotkey, and fire it in-game. You don't need Python or anything else.

SET IT UP
1. Unzip this download first: right-click the zip -> "Extract All...".
2. Open the extracted folder and double-click "Install.bat".
   It adds "El ayudante Tink Tonk" to your Desktop and Start menu and opens it.
   (Prefer not to install? Just run app\\TinkTonk.exe directly.)
3. If Windows says "Windows protected your PC", click "More info" ->
   "Run anyway". That shows for any small app without a paid code-signing
   certificate.

USE IT
- Pick or make a macro on the left. Add steps with + Key / + Mouse / + Delay,
  or press REC (F8) and play it out.
- Pick a play mode. HOLD runs while you hold the hotkey (great for
  forward + mine), ONCE / REPEAT run per press.
- Click the big HOTKEY keycap and press the key (or mouse side button) you
  want. Press it in-game to fire the macro.
- F6 plays / stops the selected macro. F8 records.

SAFE MODE (on by default) blocks endless loops and caps repeats at 10, so
it stays a macro tool, not a bot. Every macro starts because you pressed its
key. Check your game's rules if you turn Safe Mode off.

Your macros are saved automatically in %APPDATA%\\TinkTonk.
To remove the app, run "Uninstall.bat".
"""

INSTALL_BAT = r'''@echo off
setlocal
title El ayudante Tink Tonk - setup
if not exist "%~dp0app\TinkTonk.exe" (
  echo.
  echo  Unzip this download first: right-click the zip, choose "Extract All...",
  echo  then run Install.bat from the extracted folder.
  echo.
  pause
  exit /b 1
)
set "DEST=%LOCALAPPDATA%\Programs\TinkTonk"
echo.
echo  Installing El ayudante Tink Tonk to %DEST%
taskkill /im TinkTonk.exe /f >nul 2>nul
if exist "%DEST%" rmdir /s /q "%DEST%"
xcopy "%~dp0app" "%DEST%\" /e /i /q /y >nul
if errorlevel 1 goto fail
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { $s = $w.CreateShortcut((Join-Path $dir 'El ayudante Tink Tonk.lnk')); $s.TargetPath = '%DEST%\TinkTonk.exe'; $s.WorkingDirectory = '%DEST%'; $s.IconLocation = '%DEST%\TinkTonk.exe,0'; $s.Description = 'El ayudante Tink Tonk - macro tool'; $s.Save() }"
if errorlevel 1 goto fail
echo.
echo  Done. El ayudante Tink Tonk is on your desktop and in the Start menu.
echo  You can delete this download folder now.
echo.
start "" "%DEST%\TinkTonk.exe"
pause
exit /b 0

:fail
echo.
echo  Setup failed. Scroll up to see the error.
pause
exit /b 1
'''

UNINSTALL_BAT = r'''@echo off
setlocal
title El ayudante Tink Tonk - uninstall
taskkill /im TinkTonk.exe /f >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { Remove-Item -LiteralPath (Join-Path $dir 'El ayudante Tink Tonk.lnk') -ErrorAction SilentlyContinue }"
if exist "%LOCALAPPDATA%\Programs\TinkTonk" rmdir /s /q "%LOCALAPPDATA%\Programs\TinkTonk"
echo.
echo  El ayudante Tink Tonk was removed.
echo  Your saved macros are still in %APPDATA%\TinkTonk - delete that folder too if you want them gone.
echo.
pause
'''


def version():
    src = open(os.path.join(HERE, "keyframe.py"), encoding="utf-8").read()
    return re.search(r'^VERSION = "([^"]+)"', src, re.M).group(1)


def build():
    ico = os.path.join(HERE, "keyframe.ico")
    b = os.path.join(HERE, "build")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--name", "TinkTonk", "--icon", ico, "--add-data", f"{ico}{os.pathsep}.",
           "--hidden-import", "pynput.keyboard._win32", "--hidden-import", "pynput.mouse._win32",
           "--distpath", os.path.join(b, "dist"), "--workpath", os.path.join(b, "work"),
           "--specpath", b, os.path.join(HERE, "keyframe.py")]
    print("Building TinkTonk.exe - this takes a minute...")
    subprocess.run(cmd, check=True)


def write_text(path, text, crlf=False):
    with open(path, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as f:
        f.write(text)


def package(ver):
    built = os.path.join(HERE, "build", "dist", "TinkTonk")
    if not os.path.isfile(os.path.join(built, "TinkTonk.exe")):
        raise SystemExit("Couldn't find build\\dist\\TinkTonk\\TinkTonk.exe - the build didn't finish.")
    stage_root = os.path.join(HERE, "build", "release")
    shutil.rmtree(stage_root, ignore_errors=True)
    stage = os.path.join(stage_root, NAME)
    shutil.copytree(built, os.path.join(stage, "app"))
    write_text(os.path.join(stage, "START HERE.txt"), START_HERE.format(ver=ver), crlf=True)
    write_text(os.path.join(stage, "Install.bat"), INSTALL_BAT, crlf=True)
    write_text(os.path.join(stage, "Uninstall.bat"), UNINSTALL_BAT, crlf=True)

    zip_path = os.path.join(HERE, f"{NAME} v{ver}.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, _dirs, files in os.walk(stage):
            for f in files:
                full = os.path.join(folder, f)
                z.write(full, os.path.relpath(full, stage_root))
    digest = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
    write_text(zip_path + ".sha256.txt", f"{digest}  {os.path.basename(zip_path)}\n")
    shutil.rmtree(stage_root, ignore_errors=True)
    return zip_path, digest


def main():
    ver = version()
    if "--skip-build" not in sys.argv:
        build()
    zip_path, digest = package(ver)
    size = os.path.getsize(zip_path) / 1_000_000
    print()
    print(f"  Ready to share: {os.path.basename(zip_path)}  ({size:.1f} MB)")
    print(f"  SHA-256: {digest}")
    print()


if __name__ == "__main__":
    main()
