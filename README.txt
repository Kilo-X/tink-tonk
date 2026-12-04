El ayudante Tink Tonk  v1.2.1
=============================
(formerly KEYFRAME)

A Windows macro tool for your crew: build keyboard and mouse macros step by
step, give each one a hotkey, and fire it in-game.

Tink Tonk is a macro tool, not a bot: every macro starts because you pressed
its hotkey, the same way MacroGamer worked. It sends input through the standard
Windows SendInput API like MacroGamer, AutoHotkey and keyboard software do,
and it doesn't try to hide that from games. Safe Mode (on by default) blocks
endless loops and caps repeats at 10.

INSTALL
-------
1. Install Python 3.10+ from https://www.python.org/downloads/
   During setup, check "Add python.exe to PATH".
2. Double-click "Install Tink Tonk.bat".
   It builds TinkTonk.exe, installs it to %LOCALAPPDATA%\Programs\TinkTonk,
   and puts "El ayudante Tink Tonk" on your Desktop and in the Start menu.
   If you had KEYFRAME installed, it's replaced and your macros come along.
3. Run "Install Tink Tonk.bat" again whenever you change keyframe.py.

SHARE IT WITH YOUR CREW
-----------------------
Double-click "Make shareable zip.bat". It builds the app and creates
"El ayudante Tink Tonk vX.Y.Z.zip" in this folder. Send that zip: your crew
unzips it and double-clicks Install.bat. They don't need Python.
It also writes a .sha256.txt fingerprint. Post it alongside the zip so people
can check their download is exactly what you built (PowerShell:
Get-FileHash "El ayudante Tink Tonk vX.Y.Z.zip").

To remove it, double-click "Uninstall Tink Tonk.bat".
Your macros are saved automatically in %APPDATA%\TinkTonk\library.json.
"Run from source.bat" (or: py keyframe.py) runs the code without installing.

THE SCREEN
----------
Top bar      Safe Mode pill (click to toggle) · Variables · Import · Export · Settings
Left         Your macros as cards: name, play mode, step count, hotkey keycap.
             + New adds one. Delete macro (or Clear macro if it's the last one).
Top right    The selected macro:
             - MACRO: click the name to rename it.
             - PLAY MODE: HOLD / ONCE / REPEAT (n times) / LOOP.
             - HOTKEY: click the big keycap, then press a key or the middle /
               side mouse button (shown as MB3 / MB4 / MB5). "clear" removes it.
             - PLAY / STOP (F6 does the same).
Bottom       The SEQUENCE: color-coded steps.
             ● REC (F8) records you playing it out. + Key / + Mouse / + Delay
             add a step after the selected row. Edit, Duplicate, Delete, ↑ ↓.
             Double-click a step to edit it; Delete key removes it.

PLAY MODES
----------
HOLD    Runs while you hold the hotkey and keeps its keys held; let go and
        everything releases. Perfect for "forward + mine".
ONCE    Runs the sequence once per press.
REPEAT  Runs it N times per press (max 10 in Safe Mode).
LOOP    Runs until you press the hotkey again (blocked in Safe Mode).

Hotkeys are ignored while Tink Tonk itself is the active window, so typing a
macro name won't set one off. F6 and F8 are reserved (play / record).

SETTINGS
--------
Recording: record delays, mouse clicks, click position, mouse movement.
Default delay for new Delay steps. Safe Mode.

VARIABLES
---------
Named millisecond values shared by all macros. Use one in a delay as $name
(e.g. $jump_gap). Change it once and every delay that uses it updates.

SHARING MACROS
--------------
Export saves the selected macro to a .tinktonk file. Import adds macros from
.tinktonk files (old .keyframe files work too). Imported macros never take a
hotkey you're already using.

KEY NAMES
---------
a–z, 0–9, num0–num9, space, enter, shift, ctrl, alt, tab, esc, backspace,
delete, insert, home, end, page_up, page_down, caps_lock, up, down, left,
right, f1–f12.  Mouse buttons: left, right, middle, x1, x2.

NOTES
-----
- Delays are accurate to about 1 ms, but games only read input once per frame,
  so gaps shorter than one frame (~16 ms at 60 FPS) may land in the same frame.
- Some games prohibit or block simulated input. Check your game's rules.
- If a game runs as administrator, Tink Tonk must too for input to reach it.
- Windows Defender / SmartScreen sometimes flags homemade apps that read the
  keyboard. Choose "More info" -> "Run anyway" for your own build.
- If something goes wrong, details are saved in %APPDATA%\TinkTonk\error.log.
