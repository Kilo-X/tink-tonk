"""
El ayudante Tink Tonk
A keyboard and mouse macro tool for Windows (formerly KEYFRAME).
Built with Python + Tkinter; uses pynput for input capture/playback.
"""
import copy
import json
import os
import shutil
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    from pynput import keyboard, mouse
except Exception:
    keyboard = mouse = None

try:
    import ctypes
    _winmm = ctypes.windll.winmm  # Windows only
except Exception:
    _winmm = None

APP = "El ayudante Tink Tonk"
VERSION = "1.2.1"
APP_ID = "TinkTonk.MacroTool.1"
DATA_DIR = "TinkTonk"          # %APPDATA%\TinkTonk
OLD_DATA_DIR = "KEYFRAME"      # v1.0/v1.1 data folder, migrated on first run
PROFILE_EXT = ".tinktonk"

FONT, FONT_SB, FONT_BLACK, MONO = "Segoe UI", "Segoe UI Semibold", "Segoe UI Black", "Consolas"
BG = "#0b0e13"
SURFACE = "#12161d"
STRIPE = "#141921"
RAISED = "#1a2029"
RAISED2 = "#222a35"
SELECT = "#22395c"
LINE = "#2a3340"
TEXT = "#e8edf3"
MUTED = "#8a95a6"
DIM = "#566173"
ACCENT = "#6aa8ff"
ACCENT_HI = "#8dbcff"
INK = "#0b0e13"
GREEN = "#3ee6a0"
GREEN_BG = "#0f2a20"
RED = "#ff5c72"
RED_BG = "#33141b"
AMBER = "#ffb547"
AMBER_BG = "#33270f"
VIOLET = "#b48cff"

STATUS_STYLE = {
    "ready": ("READY", GREEN, GREEN_BG),
    "record": ("RECORDING", RED, RED_BG),
    "play": ("PLAYING", ACCENT, "#132540"),
    "bind": ("BINDING", AMBER, AMBER_BG),
}
EVENT_STYLE = {
    "key_down": ("▼   KEY DOWN", GREEN),
    "key_up": ("▲   KEY UP", "#7cc9a8"),
    "delay": ("◷   DELAY", AMBER),
    "mouse_down": ("●   MOUSE DOWN", VIOLET),
    "mouse_up": ("○   MOUSE UP", "#9a86c8"),
    "mouse_move": ("➜   MOUSE MOVE", ACCENT),
}
MODE_LABELS = {"hold": "Hold", "once": "Once", "repeat": "Repeat", "loop": "Loop"}
MODE_HINTS = {
    "hold": "Runs while you hold the hotkey and keeps its keys held. Let go and everything releases.",
    "once": "Runs the sequence once each time you press the hotkey.",
    "repeat": "Runs the sequence this many times each time you press the hotkey.",
    "loop": "Runs over and over until you press the hotkey again.",
}
BTN_KINDS = {                     # base bg, fg, hover bg
    "primary": (ACCENT, INK, ACCENT_HI),
    "ghost": (RAISED, TEXT, RAISED2),
    "subtle": (BG, MUTED, RAISED),
    "danger": (RAISED, RED, "#3a1c25"),
    "rec": (RAISED, RED, "#3a1c25"),
    "rec_on": (RED, INK, "#ff7d8f"),
    "seg": (RAISED, MUTED, RAISED2),
    "seg_on": (ACCENT, INK, ACCENT_HI),
}

SPIN_MARGIN = 0.002          # last stretch of each delay is spin-waited (s)
MOVE_INTERVAL = 0.015        # min gap between recorded mouse moves (s)
MOUSE_BUTTONS = ("left", "right", "middle", "x1", "x2")
BINDABLE_BUTTONS = ("middle", "x1", "x2")   # left/right are too easy to misfire
RESERVED_KEYS = ("f6", "f8")
MODES = ("hold", "once", "repeat", "loop")
SAFE_MAX_REPEAT = 10         # community-safe cap on "Repeat N times"
DEFAULT_SETTINGS = {
    "community_safe": True,
    "record_delays": True,
    "record_moves": False,
    "record_clicks": True,
    "click_position": True,
    "default_delay": 20,
}

# Windows low-level hook flags for input that was simulated by a program.
# Filtering it out means Tink Tonk never reacts to (or records) its own playback.
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01


def _kb_filter(msg, data):
    return not (getattr(data, "flags", 0) & LLKHF_INJECTED)


def _ms_filter(msg, data):
    return not (getattr(data, "flags", 0) & LLMHF_INJECTED)


# ---------------------------------------------------------------- key names --

def _build_key_maps():
    if keyboard is None:
        return {}, {}
    names = ["space", "enter", "tab", "esc", "backspace", "delete", "insert",
             "home", "end", "page_up", "page_down", "up", "down", "left",
             "right", "caps_lock", "shift", "ctrl", "alt"]
    names += [f"f{i}" for i in range(1, 13)]
    to_name, to_key = {}, {}
    for n in names:
        k = getattr(keyboard.Key, n, None)
        if k is not None:
            to_name[k] = n
            to_key[n] = k
    for base in ("shift", "ctrl", "alt"):
        for side in ("_l", "_r"):
            k = getattr(keyboard.Key, base + side, None)
            if k is not None:
                to_name.setdefault(k, base)
    return to_name, to_key


KEY_TO_NAME, NAME_TO_KEY = _build_key_maps()


def key_to_name(k):
    """pynput key -> stable lowercase name ('w', '5', 'num3', 'space', 'f4')."""
    if keyboard is not None and isinstance(k, keyboard.KeyCode):
        vk = getattr(k, "vk", None)
        # Use the virtual-key code for letters/digits so Ctrl/Shift don't change them.
        if vk is not None:
            if 0x41 <= vk <= 0x5A: return chr(vk).lower()
            if 0x30 <= vk <= 0x39: return chr(vk)
            if 0x60 <= vk <= 0x69: return f"num{vk - 0x60}"
        ch = getattr(k, "char", None)
        if ch and len(ch) == 1 and ch.isprintable():
            return ch.lower()
        return None
    return KEY_TO_NAME.get(k)


def name_to_key(name):
    n = name.strip().lower()
    if n in NAME_TO_KEY:
        return NAME_TO_KEY[n]
    if len(n) == 4 and n.startswith("num") and n[3].isdigit():
        return keyboard.KeyCode.from_vk(0x60 + int(n[3]))
    if len(n) == 1:
        return n
    raise ValueError(f"Unsupported key: {name}")


def bind_text(b):
    if not b: return "—"
    if b.startswith("mouse_"): return "Mouse " + b[6:].upper()
    return b.upper()


def cap_text(b):
    """Short label for a hotkey keycap."""
    if not b: return "—"
    return {"mouse_middle": "MB3", "mouse_x1": "MB4", "mouse_x2": "MB5"}.get(b, b.upper())


class FlatButton(tk.Label):
    """Flat, hoverable button (tk.Button can't be styled this cleanly on Windows)."""
    def __init__(self, parent, text, command, kind="ghost", size=9, bold=True, font=None,
                 padx=12, pady=6, **kw):
        self.command, self.kind, self.enabled = command, kind, True
        bg, fg, _ = BTN_KINDS[kind]
        super().__init__(parent, text=text, bg=bg, fg=fg, padx=padx, pady=pady, cursor="hand2",
                         font=font or ((FONT_SB if bold else FONT), size), **kw)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)

    def _enter(self, _e=None):
        if self.enabled: self.config(bg=BTN_KINDS[self.kind][2])

    def _leave(self, _e=None):
        self.config(bg=BTN_KINDS[self.kind][0])

    def _click(self, e):
        if not self.enabled or not self.command: return
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()

    def set_kind(self, kind):
        self.kind = kind
        bg, fg, _ = BTN_KINDS[kind]
        self.config(bg=bg, fg=fg if self.enabled else DIM)

    def set_enabled(self, on):
        self.enabled = on
        bg, fg, _ = BTN_KINDS[self.kind]
        self.config(bg=bg, fg=fg if on else DIM, cursor="hand2" if on else "arrow")


# ------------------------------------------------------------------ storage --

def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, DATA_DIR)
    if not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
        old = os.path.join(base, OLD_DATA_DIR, "library.json")
        if os.path.exists(old):     # bring macros over from KEYFRAME v1.0/v1.1
            try: shutil.copy2(old, os.path.join(d, "library.json"))
            except OSError: pass
    return d


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def new_macro(name="Macro 1"):
    return {"name": name, "events": [], "bind": "", "mode": "once", "repeat": 1}


def normalize_macro(m, fallback_name="Macro"):
    out = new_macro(str(m.get("name") or fallback_name))
    ev = m.get("events", [])
    out["events"] = [dict(e) for e in ev if isinstance(e, dict) and "type" in e] if isinstance(ev, list) else []
    out["bind"] = str(m.get("bind") or "")
    out["mode"] = m.get("mode") if m.get("mode") in MODES else "once"
    try: out["repeat"] = max(1, int(m.get("repeat", 1)))
    except (TypeError, ValueError): out["repeat"] = 1
    return out


def example_macro():
    m = new_macro("Forward jump")
    m["events"] = [
        {"type": "key_down", "key": "w"},
        {"type": "delay", "ms": "$jump_gap"},
        {"type": "key_down", "key": "space"},
        {"type": "delay", "ms": "$jump_hold"},
        {"type": "key_up", "key": "space"},
        {"type": "key_up", "key": "w"},
    ]
    return m


def example_hold_macro():
    m = new_macro("Forward + mine")
    m["mode"] = "hold"
    m["events"] = [
        {"type": "key_down", "key": "w"},
        {"type": "mouse_down", "button": "left"},
    ]
    return m


# ---------------------------------------------------------------------- app --

class TinkTonkApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP)
        self.root.geometry("1200x760")
        self.root.minsize(1100, 680)
        self.root.configure(bg=BG)

        self.library_path = os.path.join(app_dir(), "library.json")
        self.settings = dict(DEFAULT_SETTINGS)
        self.macros, self.variables, self.cur = [], {}, 0
        self.load_library()

        self.playing = False
        self.stop_event = threading.Event()
        self.recording = False
        self.rec_held = set()
        self.record_last = 0.0
        self.last_move = 0.0
        self.capturing = False
        self.hold_bind = None
        self.down = set()
        self._loading = False
        self._save_job = None

        # Ask Windows for 1 ms timer resolution (default is ~15.6 ms).
        self.timer_boost = False
        if _winmm is not None:
            try: self.timer_boost = _winmm.timeBeginPeriod(1) == 0
            except Exception: pass

        self._configure_style()
        self._build()
        self._start_input_listeners()
        self.load_current_into_ui()
        if not os.path.exists(self.library_path):
            self.schedule_save()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------ helpers --
    @property
    def macro(self):
        return self.macros[self.cur]

    @property
    def events(self):
        return self.macro["events"]

    def _configure_style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("KF.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                    rowheight=32, borderwidth=0, relief="flat", font=(FONT, 10))
        s.configure("KF.Treeview.Heading", background=SURFACE, foreground=DIM, relief="flat",
                    borderwidth=0, font=(FONT_SB, 8), padding=(6, 8))
        s.map("KF.Treeview.Heading", background=[("active", SURFACE)], foreground=[("active", MUTED)])
        s.map("KF.Treeview", background=[("selected", SELECT)], foreground=[("selected", "#ffffff")])
        try:
            s.layout("KF.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])   # no border
        except tk.TclError:
            pass
        s.configure("KF.Vertical.TScrollbar", background=RAISED, troughcolor=SURFACE, bordercolor=SURFACE,
                    lightcolor=RAISED, darkcolor=RAISED, arrowcolor=MUTED, gripcount=0, relief="flat")
        s.map("KF.Vertical.TScrollbar", background=[("active", RAISED2)])
        s.configure("TCombobox", fieldbackground=RAISED, background=RAISED, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=LINE, lightcolor=RAISED, darkcolor=RAISED)
        s.map("TCombobox", fieldbackground=[("readonly", RAISED)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", RAISED)], selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", RAISED)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SELECT)
        self.root.option_add("*TCombobox*Listbox.font", f"{{{FONT}}} 10")

    # ------------------------------------------------------- ui helpers --
    def text(self, parent, text, size=9, color=None, font=None, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or parent.cget("bg"), fg=color or TEXT,
                        font=font or (FONT, size), **kw)

    def caption(self, parent, text, bg=None):
        return self.text(parent, text, 8, DIM, (FONT_SB, 8), bg)

    def entry(self, parent, var, width=10, size=10, font=None, **kw):
        return tk.Entry(parent, textvariable=var, width=width, bg=RAISED, fg=TEXT,
                        insertbackground=ACCENT, relief="flat", bd=0, highlightthickness=1,
                        highlightbackground=LINE, highlightcolor=ACCENT, disabledbackground=SURFACE,
                        disabledforeground=DIM, font=font or (FONT, size), **kw)

    def btn(self, parent, text, command, kind="ghost", **kw):
        return FlatButton(parent, text, command, kind, **kw)

    def keycap(self, parent, text, size=8):
        return tk.Label(parent, text=text, bg=RAISED2, fg=TEXT, font=(MONO, size, "bold"),
                        padx=6, pady=0, highlightthickness=1, highlightbackground=LINE)

    def check(self, parent, text, var):
        bg = parent.cget("bg")
        return tk.Checkbutton(parent, text=text, variable=var, bg=bg, fg=TEXT, selectcolor=RAISED,
                              activebackground=bg, activeforeground=TEXT, highlightthickness=0, bd=0,
                              font=(FONT, 10), cursor="hand2", anchor="w")

    def dialog(self, title):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=SURFACE)
        win.transient(self.root)
        win.resizable(False, False)
        return win

    def show_dialog(self, win):
        """Center a dialog over the main window and make it modal."""
        try:
            win.update_idletasks()
            x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass
        try:
            win.grab_set()
        except tk.TclError:
            win.after(50, lambda: win.winfo_exists() and win.grab_set())

    def _make_vars(self):
        self.setting_vars = {}
        for key in ("record_delays", "record_clicks", "click_position", "record_moves"):
            v = tk.BooleanVar(value=bool(self.settings[key]))
            v.trace_add("write", lambda *_, k=key, var=v: self.on_setting_change(k, var))
            self.setting_vars[key] = v
        self.default_delay_var = tk.StringVar(value=str(self.settings["default_delay"]))
        self.default_delay_var.trace_add("write", lambda *_: self.on_default_delay_change())
        self.safe_var = tk.BooleanVar(value=bool(self.settings["community_safe"]))
        self.safe_var.trace_add("write", lambda *_: self.on_safe_change())

    # -------------------------------------------------------------- build --
    def _build(self):
        self._make_vars()

        header = tk.Frame(self.root, bg=BG, padx=22, pady=14)
        header.pack(fill="x")
        logo = tk.Canvas(header, width=30, height=30, bg=BG, highlightthickness=0, bd=0)
        logo.pack(side="left")
        logo.create_polygon(15, 1, 29, 15, 15, 29, 1, 15, fill=ACCENT, outline="")
        logo.create_polygon(15, 9, 21, 15, 15, 21, 9, 15, fill=BG, outline="")
        self.text(header, "El ayudante", font=(FONT_SB, 11), color=MUTED, bg=BG).pack(side="left", padx=(12, 0), pady=(4, 0))
        self.text(header, "Tink Tonk", font=(FONT_BLACK, 17), bg=BG).pack(side="left", padx=(6, 0))
        self.status_pill = tk.Label(header, font=(FONT_SB, 8), padx=10, pady=3)
        self.status_pill.pack(side="left", padx=(18, 0), pady=(3, 0))

        self.btn(header, "⚙  Settings", self.settings_window, "subtle").pack(side="right")
        self.btn(header, "Export", self.export_macro, "subtle").pack(side="right", padx=(0, 2))
        self.btn(header, "Import", self.import_macros, "subtle").pack(side="right", padx=(0, 2))
        self.btn(header, "Variables", self.variables_window, "subtle").pack(side="right", padx=(0, 2))
        self.safe_pill = tk.Label(header, font=(FONT_SB, 8), padx=10, pady=3, cursor="hand2")
        self.safe_pill.pack(side="right", padx=(0, 16), pady=(3, 0))
        self.safe_pill.bind("<Button-1>", lambda _e: self.safe_var.set(not self.safe_var.get()))

        footer = tk.Frame(self.root, bg=BG, padx=22, pady=10)
        footer.pack(side="bottom", fill="x")
        self.status_text = tk.StringVar(value="Ready.")
        self.text(footer, f"v{VERSION}", 8, DIM, bg=BG).pack(side="right")
        self.text(footer, "F6  play / stop      F8  record      Esc  cancel bind", 8, DIM, bg=BG).pack(side="right", padx=(0, 20))
        tk.Label(footer, textvariable=self.status_text, bg=BG, fg=MUTED, font=(FONT, 9),
                 anchor="w").pack(side="left", fill="x", expand=True)

        body = tk.Frame(self.root, bg=BG, padx=22)
        body.pack(fill="both", expand=True)
        self._build_library(body)
        main = tk.Frame(body, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=(14, 0))
        self._build_hero(main)
        self._build_sequence(main)
        self.root.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.set_status("Ready. Bind a hotkey to a macro, then press it in-game.")

    def _build_library(self, parent):
        lib = tk.Frame(parent, bg=SURFACE, width=250)
        lib.pack(side="left", fill="y")
        lib.pack_propagate(False)
        head = tk.Frame(lib, bg=SURFACE, padx=16, pady=14)
        head.pack(fill="x")
        self.caption(head, "MACROS").pack(side="left")
        self.lib_count = self.text(head, "", 8, DIM, (FONT_SB, 8))
        self.lib_count.pack(side="left", padx=(6, 0))
        self.btn(head, "+  New", self.new_macro, "primary", size=8, padx=10, pady=3).pack(side="right")
        self.delete_macro_btn = self.btn(lib, "Delete macro", self.delete_macro, "danger", size=8, pady=6)
        self.delete_macro_btn.pack(side="bottom", fill="x", padx=12, pady=12)
        self.lib_canvas = tk.Canvas(lib, bg=SURFACE, highlightthickness=0, bd=0)
        self.lib_canvas.pack(fill="both", expand=True, padx=8)
        self.lib_inner = tk.Frame(self.lib_canvas, bg=SURFACE)
        self._lib_win = self.lib_canvas.create_window((0, 0), window=self.lib_inner, anchor="nw")
        self.lib_inner.bind("<Configure>", lambda _e: self.lib_canvas.configure(scrollregion=self.lib_canvas.bbox("all")))
        self.lib_canvas.bind("<Configure>", lambda e: self.lib_canvas.itemconfigure(self._lib_win, width=e.width))

    def _on_wheel(self, e):
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        if w is None or not str(w).startswith(str(self.lib_canvas)): return
        if self.lib_inner.winfo_reqheight() <= self.lib_canvas.winfo_height(): return
        self.lib_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _build_hero(self, parent):
        hero = tk.Frame(parent, bg=SURFACE, padx=24, pady=18)
        hero.pack(fill="x")
        hero.columnconfigure(0, weight=1)

        # Name + play mode
        left = tk.Frame(hero, bg=SURFACE)
        left.grid(row=0, column=0, sticky="nsew")
        self.caption(left, "MACRO").pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(left, textvariable=self.name_var, bg=SURFACE, fg=TEXT,
                                   insertbackground=ACCENT, relief="flat", bd=0, highlightthickness=0,
                                   font=(FONT_SB, 18), width=22)
        self.name_entry.pack(anchor="w", fill="x", pady=(2, 0))
        underline = tk.Frame(left, bg=LINE, height=1)
        underline.pack(fill="x", pady=(2, 14), padx=(0, 30))
        self.name_entry.bind("<FocusIn>", lambda _e: underline.config(bg=ACCENT))
        self.name_entry.bind("<FocusOut>", lambda _e: underline.config(bg=LINE))
        self.name_entry.bind("<Return>", lambda _e: self.root.focus_set())
        self.name_var.trace_add("write", lambda *_: self.on_name_change())

        self.caption(left, "PLAY MODE").pack(anchor="w", pady=(0, 6))
        seg_row = tk.Frame(left, bg=SURFACE)
        seg_row.pack(anchor="w")
        seg = tk.Frame(seg_row, bg=RAISED, padx=3, pady=3)
        seg.pack(side="left")
        self.mode_var = tk.StringVar(value="once")
        self.repeat_var = tk.StringVar(value="1")
        self.mode_btns = {}
        for mode in MODES:
            b = self.btn(seg, MODE_LABELS[mode].upper(), lambda m=mode: self.set_mode(m), "seg", size=8, padx=14, pady=5)
            b.pack(side="left", padx=1)
            self.mode_btns[mode] = b
        self.repeat_entry = self.entry(seg_row, self.repeat_var, 4, font=(MONO, 10, "bold"), justify="center")
        self.repeat_entry.pack(side="left", padx=(10, 5), ipady=4)
        self.repeat_lbl = self.text(seg_row, "times", 9, MUTED)
        self.repeat_lbl.pack(side="left")
        self.mode_hint = self.text(left, "", 9, MUTED, anchor="w", justify="left", wraplength=380)
        self.mode_hint.pack(anchor="w", fill="x", pady=(9, 0))
        self.mode_var.trace_add("write", lambda *_: self.on_playback_change())
        self.repeat_var.trace_add("write", lambda *_: self.on_playback_change())

        # Hotkey keycap
        hk = tk.Frame(hero, bg=SURFACE)
        hk.grid(row=0, column=1, sticky="n", padx=(20, 28))
        self.caption(hk, "HOTKEY").pack()
        cap_box = tk.Frame(hk, bg=SURFACE, width=132, height=70)
        cap_box.pack(pady=(6, 6))
        cap_box.pack_propagate(False)
        self.bind_var = tk.StringVar(value="—")
        self.bind_cap = tk.Label(cap_box, textvariable=self.bind_var, bg=RAISED2, fg=TEXT,
                                 font=(MONO, 20, "bold"), cursor="hand2", highlightthickness=2,
                                 highlightbackground=LINE)
        self.bind_cap.pack(fill="both", expand=True)
        self.bind_cap.bind("<Button-1>", lambda _e: self.start_bind())
        self.bind_cap.bind("<Enter>", lambda _e: self.capturing or self.bind_cap.config(bg=SELECT))
        self.bind_cap.bind("<Leave>", lambda _e: self.bind_cap.config(bg=RAISED2))
        row = tk.Frame(hk, bg=SURFACE)
        row.pack()
        self.bind_hint = self.text(row, "click to bind", 8, MUTED)
        self.bind_hint.pack(side="left")
        self.clear_bind_btn = self.btn(row, "clear", self.clear_bind, "subtle", size=8, bold=False, padx=6, pady=0)
        self.clear_bind_btn.pack(side="left", padx=(4, 0))

        # Play / stop
        pl = tk.Frame(hero, bg=SURFACE)
        pl.grid(row=0, column=2, sticky="n")
        self.caption(pl, "RUN").pack(anchor="w")
        self.btn(pl, "▶   PLAY", lambda: self.play(self.cur), "primary",
                 font=(FONT_BLACK, 13), padx=30, pady=13).pack(fill="x", pady=(6, 6))
        self.btn(pl, "■   STOP", self.stop, "ghost", size=9, pady=7).pack(fill="x")
        self.text(pl, "F6 plays / stops this macro", 8, DIM).pack(pady=(7, 0))

    def _build_sequence(self, parent):
        seq = tk.Frame(parent, bg=SURFACE)
        seq.pack(fill="both", expand=True, pady=(14, 0))
        tb = tk.Frame(seq, bg=SURFACE, padx=16, pady=12)
        tb.pack(fill="x")
        self.caption(tb, "SEQUENCE").pack(side="left")
        self.step_count = self.text(tb, "", 8, DIM, (FONT_SB, 8))
        self.step_count.pack(side="left", padx=(6, 0))
        self.rec_btn = self.btn(tb, "●  REC   F8", lambda: self.toggle_record(from_button=True), "rec",
                                size=8, padx=12, pady=5)
        self.rec_btn.pack(side="left", padx=(18, 10))
        small = dict(size=8, padx=10, pady=5)
        self.btn(tb, "+ Key", lambda: self.quick_add("key_down"), "ghost", **small).pack(side="left", padx=2)
        self.btn(tb, "+ Mouse", lambda: self.quick_add("mouse_down"), "ghost", **small).pack(side="left", padx=2)
        self.delay_btn = self.btn(tb, f"+ Delay {self.settings['default_delay']}ms", lambda: self.quick_add("delay"), "ghost", **small)
        self.delay_btn.pack(side="left", padx=2)
        for label, cmd, kind in [("↓", lambda: self.move(1), "ghost"), ("↑", lambda: self.move(-1), "ghost"),
                                 ("Delete", self.delete, "danger"), ("Duplicate", self.duplicate, "ghost"),
                                 ("Edit", self.edit_event, "ghost")]:
            self.btn(tb, label, cmd, kind, **small).pack(side="right", padx=2)

        wrap = tk.Frame(seq, bg=SURFACE)
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        cols = ("idx", "event", "input", "timing")
        self.table = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse", style="KF.Treeview")
        for c, t in zip(cols, ("#", "ACTION", "INPUT", "TIMING")):
            self.table.heading(c, text=t, anchor="center" if c == "idx" else "w")
        self.table.column("idx", width=52, anchor="center", stretch=False)
        self.table.column("event", width=170, anchor="w")
        self.table.column("input", width=230, anchor="w")
        self.table.column("timing", width=170, anchor="w")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.table.yview, style="KF.Vertical.TScrollbar")
        self.table.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        for kind, (_label, color) in EVENT_STYLE.items():
            self.table.tag_configure(kind, foreground=color)
        self.table.tag_configure("odd", background=STRIPE)
        self.table.bind("<Double-1>", lambda _e: self.edit_event())
        self.table.bind("<Delete>", lambda _e: self.delete())
        self.table.bind("<Control-d>", lambda _e: self.duplicate())
        self.empty_lbl = tk.Label(wrap, bg=SURFACE, fg=DIM, font=(FONT, 10), justify="center",
                                  text="No steps yet\n\nPress  ● REC  (F8) and play it out,\n"
                                       "or add steps with  + Key  /  + Mouse  /  + Delay")

    # ------------------------------------------------------------- status --
    def set_status(self, text, state="ready"):
        self.status_text.set(text)
        word, fg, bg = STATUS_STYLE[state]
        self.status_pill.config(text=f"●  {word}", fg=fg, bg=bg)

    # ----------------------------------------------------------- library --
    def load_library(self):
        data = None
        try:
            with open(self.library_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            pass
        except Exception:
            # Keep a copy of an unreadable library instead of overwriting it.
            try: os.replace(self.library_path, self.library_path + ".bad")
            except OSError: pass
        if isinstance(data, dict):
            self.macros = [normalize_macro(m, f"Macro {i+1}") for i, m in enumerate(data.get("macros", []))
                           if isinstance(m, dict)]
            vars_ = data.get("variables", {})
            if isinstance(vars_, dict):
                self.variables = {str(k): int(v) for k, v in vars_.items() if isinstance(v, (int, float))}
            s = data.get("settings", {})
            if isinstance(s, dict):
                for k in DEFAULT_SETTINGS:
                    if k in s: self.settings[k] = type(DEFAULT_SETTINGS[k])(s[k])
            self.cur = data.get("current", 0) if isinstance(data.get("current"), int) else 0
        if not self.macros:
            self.macros = [example_hold_macro(), example_macro()]
            self.variables = self.variables or {"jump_gap": 20, "jump_hold": 100}
        self.cur = min(max(0, self.cur), len(self.macros) - 1)

    def save_library(self):
        self._save_job = None
        data = {"app": APP, "version": VERSION, "current": self.cur, "settings": self.settings,
                "variables": self.variables, "macros": self.macros}
        tmp = self.library_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, self.library_path)
        except Exception as ex:
            self.status_text.set(f"Couldn't save library: {ex}")

    def schedule_save(self):
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(400, self.save_library)

    # ----------------------------------------------------- macro library --
    def card_subtitle(self, m):
        n = len(m["events"])
        mode = f"Repeat ×{m['repeat']}" if m["mode"] == "repeat" else MODE_LABELS[m["mode"]]
        return f"{mode}  ·  {n} step{'s' if n != 1 else ''}"

    def refresh_macro_list(self):
        for w in self.lib_inner.winfo_children():
            w.destroy()
        self.card_names, self.card_subs = [], []
        for i, m in enumerate(self.macros):
            sel = i == self.cur
            bg = RAISED if sel else SURFACE
            card = tk.Frame(self.lib_inner, bg=bg, cursor="hand2")
            card.pack(fill="x", pady=2)
            bar = tk.Frame(card, bg=ACCENT if sel else bg, width=3, cursor="hand2")
            bar.pack(side="left", fill="y")
            inner = tk.Frame(card, bg=bg, padx=12, pady=9, cursor="hand2")
            inner.pack(side="left", fill="both", expand=True)
            top = tk.Frame(inner, bg=bg, cursor="hand2")
            top.pack(fill="x")
            parts = [card, inner, top]
            if m["bind"]:
                cap = self.keycap(top, cap_text(m["bind"]), 8)
                cap.config(cursor="hand2")
                cap.pack(side="right", padx=(6, 0))
                cap.bind("<Button-1>", lambda _e, i=i: self.select_macro(i))
            name = tk.Label(top, text=m["name"] or "(unnamed)", bg=bg, fg=TEXT if sel else "#c3ccd8",
                            font=(FONT_SB, 10), anchor="w", cursor="hand2")
            name.pack(side="left", fill="x", expand=True)
            sub = tk.Label(inner, text=self.card_subtitle(m), bg=bg, fg=MUTED, font=(FONT, 8),
                           anchor="w", cursor="hand2")
            sub.pack(fill="x")
            parts += [name, sub]
            if not sel:
                parts.append(bar)
            for w in parts + [bar]:
                w.bind("<Button-1>", lambda _e, i=i: self.select_macro(i))
            if not sel:
                for w in parts:
                    w.bind("<Enter>", lambda _e, ps=parts: [p.config(bg=RAISED) for p in ps])
                    w.bind("<Leave>", lambda _e, ps=parts: [p.config(bg=SURFACE) for p in ps])
            self.card_names.append(name)
            self.card_subs.append(sub)
        self.lib_count.config(text=str(len(self.macros)))
        self.delete_macro_btn.config(text="Clear macro" if len(self.macros) == 1 else "Delete macro")

    def update_card(self):
        if getattr(self, "card_names", None) and self.cur < len(self.card_names):
            self.card_names[self.cur].config(text=self.macro["name"] or "(unnamed)")
            self.card_subs[self.cur].config(text=self.card_subtitle(self.macro))

    def load_current_into_ui(self):
        self._loading = True
        m = self.macro
        self.name_var.set(m["name"])
        self.mode_var.set(m["mode"])
        self.repeat_var.set(str(m["repeat"]))
        self._loading = False
        self.update_bind_ui()
        self.apply_safe_ui()
        self.refresh_macro_list()
        self.refresh()

    def select_macro(self, i):
        if i == self.cur or not (0 <= i < len(self.macros)): return
        if self.recording: self.stop_record()
        if self.capturing: self.cancel_bind()
        self.cur = i
        self.load_current_into_ui()
        self.schedule_save()

    def new_macro(self):
        names = {m["name"] for m in self.macros}
        n = len(self.macros) + 1
        while f"Macro {n}" in names: n += 1
        if self.recording: self.stop_record()
        if self.capturing: self.cancel_bind()
        self.macros.append(new_macro(f"Macro {n}"))
        self.cur = len(self.macros) - 1
        self.load_current_into_ui()
        self.name_entry.focus_set()
        self.name_entry.select_range(0, "end")
        self.schedule_save()

    def delete_macro(self):
        last = len(self.macros) == 1
        name = self.macro["name"] or "(unnamed)"
        if last:
            title, q = "Clear macro", f"Clear “{name}”? This removes all of its steps and its hotkey."
        else:
            title, q = "Delete macro", f"Delete “{name}”? This can't be undone."
        if not messagebox.askyesno(title, q, parent=self.root):
            return
        if self.recording: self.stop_record()
        if self.capturing: self.cancel_bind()
        if last:
            self.macros[0] = new_macro("Macro 1")
        else:
            del self.macros[self.cur]
            self.cur = min(self.cur, len(self.macros) - 1)
        self.load_current_into_ui()
        self.schedule_save()

    def on_name_change(self):
        if self._loading: return
        self.macro["name"] = self.name_var.get()
        self.update_card()
        self.schedule_save()

    def set_mode(self, mode):
        if mode == "loop" and self.settings["community_safe"]:
            self.set_status("Loop is off while Safe Mode is on. Click SAFE MODE at the top to change that.")
            return
        self.mode_var.set(mode)

    def on_playback_change(self):
        self.update_mode_ui()
        if self._loading: return
        self.macro["mode"] = self.mode_var.get() if self.mode_var.get() in MODES else "once"
        try:
            self.macro["repeat"] = max(1, int(self.repeat_var.get()))
        except ValueError:
            pass   # keep last valid value while the user is typing
        self.update_card()
        self.schedule_save()

    def update_mode_ui(self):
        mode = self.mode_var.get()
        safe = self.settings["community_safe"]
        for m, b in self.mode_btns.items():
            b.set_kind("seg_on" if m == mode else "seg")
            b.set_enabled(m == mode or not (m == "loop" and safe))
        rep = mode == "repeat"
        self.repeat_entry.config(state="normal" if rep else "disabled")
        self.repeat_lbl.config(fg=MUTED if rep else DIM)
        hint = MODE_HINTS.get(mode, "")
        if rep and safe: hint += f" Safe Mode caps this at {SAFE_MAX_REPEAT}."
        if mode == "loop" and safe: hint = "Loop is blocked while Safe Mode is on. Pick another mode."
        self.mode_hint.config(text=hint, fg=AMBER if (mode == "loop" and safe) else MUTED)

    def on_setting_change(self, key, var):
        try: self.settings[key] = bool(var.get())
        except tk.TclError: return
        self.schedule_save()

    def on_safe_change(self):
        try: self.settings["community_safe"] = bool(self.safe_var.get())
        except tk.TclError: return
        self.apply_safe_ui()
        self.schedule_save()
        if self.settings["community_safe"]:
            self.set_status(f"Safe Mode on: no endless loops, repeats capped at {SAFE_MAX_REPEAT}.")
        else:
            self.set_status("Safe Mode off. Check your game's rules before using loops.")

    def apply_safe_ui(self):
        if self.settings["community_safe"]:
            self.safe_pill.config(text="◆  SAFE MODE", fg=GREEN, bg=GREEN_BG)
        else:
            self.safe_pill.config(text="◇  SAFE MODE OFF", fg=AMBER, bg=AMBER_BG)
        self.update_mode_ui()

    def on_default_delay_change(self):
        try:
            self.settings["default_delay"] = max(0, int(self.default_delay_var.get()))
        except ValueError:
            return
        self.delay_btn.config(text=f"+ Delay {self.settings['default_delay']}ms")
        self.schedule_save()

    def update_bind_ui(self):
        if self.capturing:
            self.bind_var.set("?")
            self.bind_cap.config(fg=AMBER, highlightbackground=AMBER, font=(MONO, 20, "bold"))
            self.bind_hint.config(text="press a key · Esc cancels", fg=AMBER)
            return
        b = self.macro["bind"]
        t = cap_text(b)
        self.bind_var.set(t)
        self.bind_cap.config(fg=TEXT if b else DIM, highlightbackground=ACCENT if b else LINE,
                             font=(MONO, 20 if len(t) <= 4 else 13, "bold"))
        self.bind_hint.config(text="click to rebind" if b else "click to bind", fg=MUTED)
        self.clear_bind_btn.set_enabled(bool(b))

    # ------------------------------------------------------------- table --
    def selected(self):
        s = self.table.selection()
        return int(s[0]) if s else None

    def insert_index(self):
        s = self.selected()
        return s + 1 if s is not None else len(self.events)

    def delay_text(self, raw):
        if isinstance(raw, str) and raw.startswith("$"):
            v = self.variables.get(raw[1:])
            return f"{raw}  ·  {v} ms" if v is not None else f"{raw}  ·  undefined!"
        return f"{raw} ms"

    def refresh(self, select=None):
        self.table.delete(*self.table.get_children())
        for i, e in enumerate(self.events):
            kind = e.get("type", "")
            label = EVENT_STYLE.get(kind, (kind.upper(), TEXT))[0]
            inp, val = "", ""
            if kind in ("key_down", "key_up"):
                inp = str(e.get("key", "")).upper()
            elif kind in ("mouse_down", "mouse_up"):
                inp = str(e.get("button", "left")).upper()
                if "x" in e and "y" in e:
                    inp += f"   @ {e['x']}, {e['y']}"
            elif kind == "mouse_move":
                inp = f"{e.get('x', 0)}, {e.get('y', 0)}"
            elif kind == "delay":
                val = self.delay_text(e.get("ms", 0))
            tags = (kind, "odd") if i % 2 else (kind,)
            self.table.insert("", "end", iid=str(i), values=(f"{i+1:02}", label, inp, val), tags=tags)
        if select is not None and 0 <= select < len(self.events):
            self.table.selection_set(str(select))
            self.table.see(str(select))
        n = len(self.events)
        self.step_count.config(text=f"{n} step{'s' if n != 1 else ''}")
        if n: self.empty_lbl.place_forget()
        else: self.empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        self.update_card()

    def changed(self, select=None):
        self.refresh(select)
        self.schedule_save()

    # ------------------------------------------------------------ events --
    def add_event(self):
        self.event_dialog()

    def quick_add(self, kind):
        if kind == "delay":
            pos = self.insert_index()
            self.events.insert(pos, {"type": "delay", "ms": self.settings["default_delay"]})
            self.changed(pos)
        elif kind in ("mouse_down", "mouse_up"):
            self.event_dialog(preset={"type": kind, "button": "left"})
        else:
            self.event_dialog(preset={"type": kind, "key": "w"})

    def event_dialog(self, idx=None, preset=None):
        if idx is not None:
            original = self.events[idx].copy()
        else:
            original = preset or {"type": "key_down", "key": "w"}
        win = self.dialog("Edit step" if idx is not None else "Add step")
        box = tk.Frame(win, bg=SURFACE, padx=24, pady=20)
        box.pack(fill="both", expand=True)
        self.text(box, "Edit step" if idx is not None else "Add step", font=(FONT_BLACK, 14)).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        kind = tk.StringVar(value=original.get("type", "key_down"))
        key = tk.StringVar(value=original.get("key", original.get("button", "w")))
        ms = tk.StringVar(value=str(original.get("ms", self.settings["default_delay"])))
        x = tk.StringVar(value=str(original.get("x", "")))
        y = tk.StringVar(value=str(original.get("y", "")))
        rows = [("STEP TYPE", None), ("KEY / BUTTON", key), ("DELAY  (MS OR $VARIABLE)", ms), ("MOUSE X / Y", None)]
        for r, (cap, _v) in enumerate(rows, start=1):
            self.caption(box, cap).grid(row=r, column=0, sticky="w", pady=7, padx=(0, 16))
        ttk.Combobox(box, textvariable=kind, state="readonly", width=24, font=(FONT, 10),
                     values=["key_down", "key_up", "delay", "mouse_down", "mouse_up", "mouse_move"]
                     ).grid(row=1, column=1, sticky="ew", pady=7)
        key_entry = self.entry(box, key, 26)
        key_entry.grid(row=2, column=1, sticky="ew", pady=7, ipady=6)
        self.entry(box, ms, 26).grid(row=3, column=1, sticky="ew", pady=7, ipady=6)
        xy = tk.Frame(box, bg=SURFACE)
        xy.grid(row=4, column=1, sticky="w")
        for var in (x, y):
            self.entry(xy, var, 9).pack(side="left", padx=(0, 7), ipady=6)
        self.text(box, "Keys: a–z, 0–9, num0–num9, space, enter, shift, ctrl, alt, tab, esc,\n"
                       "up / down / left / right, f1–f12, home, end, page_up, page_down\n"
                       "Buttons: left, right, middle, x1, x2  ·  leave X/Y blank to click at the cursor",
                  8, DIM, justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 4))

        def save():
            t = kind.get()
            e = {"type": t}
            if t in ("key_down", "key_up"):
                name = key.get().strip().lower()
                if not name:
                    messagebox.showerror("Missing key", "Enter a key name.", parent=win); return
                if keyboard is not None:
                    try: name_to_key(name)
                    except ValueError as ex:
                        messagebox.showerror("Unknown key", str(ex), parent=win); return
                e["key"] = name
            elif t in ("mouse_down", "mouse_up"):
                e["button"] = key.get().strip().lower() or "left"
                if e["button"] not in MOUSE_BUTTONS:
                    messagebox.showerror("Unknown button", "Use left, right, middle, x1 or x2.", parent=win); return
                xs, ys = x.get().strip(), y.get().strip()
                if xs or ys:
                    try: e["x"], e["y"] = int(xs), int(ys)
                    except ValueError:
                        messagebox.showerror("Invalid position", "Fill both X and Y with whole numbers, or leave both blank.", parent=win); return
            elif t == "delay":
                raw = ms.get().strip()
                if raw.startswith("$"):
                    if raw[1:] not in self.variables:
                        messagebox.showerror("Unknown variable", f"Define {raw} in Variables first.", parent=win); return
                    e["ms"] = raw
                else:
                    try: e["ms"] = max(0, int(float(raw)))
                    except ValueError:
                        messagebox.showerror("Invalid delay", "Enter a millisecond number or $variable.", parent=win); return
            elif t == "mouse_move":
                try: e["x"], e["y"] = int(x.get()), int(y.get())
                except ValueError:
                    messagebox.showerror("Invalid position", "X and Y must be whole numbers.", parent=win); return
            if idx is None:
                pos = self.insert_index()
                self.events.insert(pos, e)
            else:
                pos = idx
                self.events[idx] = e
            win.destroy()
            self.changed(pos)

        row = tk.Frame(box, bg=SURFACE)
        row.grid(row=6, column=0, columnspan=2, sticky="e", pady=(16, 0))
        self.btn(row, "Cancel", win.destroy, "ghost").pack(side="right", padx=(8, 0))
        self.btn(row, "Save step", save, "primary").pack(side="right")
        win.bind("<Return>", lambda _e: save())
        win.bind("<Escape>", lambda _e: win.destroy())
        self.show_dialog(win)
        key_entry.focus_set()
        key_entry.select_range(0, "end")

    def edit_event(self):
        i = self.selected()
        if i is not None: self.event_dialog(i)

    def duplicate(self):
        i = self.selected()
        if i is not None:
            self.events.insert(i + 1, self.events[i].copy())
            self.changed(i + 1)

    def delete(self):
        i = self.selected()
        if i is not None:
            del self.events[i]
            self.changed(min(i, len(self.events) - 1) if self.events else None)

    def move(self, step):
        i = self.selected()
        j = i + step if i is not None else None
        if j is not None and 0 <= j < len(self.events):
            self.events[i], self.events[j] = self.events[j], self.events[i]
            self.changed(j)

    def variables_window(self):
        win = self.dialog("Variables")
        box = tk.Frame(win, bg=SURFACE, padx=24, pady=20)
        box.pack(fill="both", expand=True)
        self.text(box, "Variables", font=(FONT_BLACK, 14)).pack(anchor="w")
        self.text(box, "Shared by all macros. Use one in a delay as $name; change it here and\n"
                       "every delay that uses it updates.", 9, MUTED, justify="left").pack(anchor="w", pady=(4, 12))
        tree = ttk.Treeview(box, columns=("name", "value"), show="headings", height=7, style="KF.Treeview")
        tree.heading("name", text="VARIABLE", anchor="w")
        tree.heading("value", text="VALUE (MS)", anchor="w")
        tree.column("name", width=220); tree.column("value", width=120)
        tree.pack(fill="both", expand=True)

        def fill():
            tree.delete(*tree.get_children())
            for n, v in self.variables.items(): tree.insert("", "end", values=(f"${n}", v))

        def refresh():
            fill()
            self.changed(self.selected())

        def add():
            n = simpledialog.askstring("Variable", "Name without $:", parent=win)
            if not n or not n.strip(): return
            v = simpledialog.askinteger("Value", "Milliseconds:", minvalue=0, parent=win)
            if v is not None:
                self.variables[n.strip().lstrip("$").replace(" ", "_")] = v
                refresh()

        def remove():
            sel = tree.selection()
            if sel:
                self.variables.pop(str(tree.item(sel[0], "values")[0]).lstrip("$"), None)
                refresh()

        row = tk.Frame(box, bg=SURFACE); row.pack(fill="x", pady=(14, 0))
        self.btn(row, "Add / update", add, "primary").pack(side="left")
        self.btn(row, "Remove", remove, "danger").pack(side="left", padx=6)
        self.btn(row, "Done", win.destroy, "ghost").pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())
        fill()
        self.show_dialog(win)

    def settings_window(self):
        win = self.dialog("Settings")
        box = tk.Frame(win, bg=SURFACE, padx=26, pady=22)
        box.pack(fill="both", expand=True)
        self.text(box, "Settings", font=(FONT_BLACK, 14)).pack(anchor="w")
        self.caption(box, "RECORDING").pack(anchor="w", pady=(16, 6))
        for key, label in [("record_delays", "Record the delays between inputs"),
                           ("record_clicks", "Record mouse clicks"),
                           ("click_position", "Record where you clicked"),
                           ("record_moves", "Record mouse movement")]:
            self.check(box, label, self.setting_vars[key]).pack(anchor="w", pady=1)
        self.caption(box, "NEW STEPS").pack(anchor="w", pady=(18, 6))
        row = tk.Frame(box, bg=SURFACE)
        row.pack(anchor="w")
        self.text(row, "Default delay", 10).pack(side="left")
        self.entry(row, self.default_delay_var, 6, font=(MONO, 10, "bold"), justify="center").pack(side="left", padx=8, ipady=3)
        self.text(row, "ms", 9, MUTED).pack(side="left")
        self.caption(box, "SAFE MODE").pack(anchor="w", pady=(18, 6))
        self.check(box, f"Community-safe: no endless loops, max {SAFE_MAX_REPEAT} repeats", self.safe_var).pack(anchor="w")
        self.text(box, "Keep this on if your game allows macros but not automation.", 8, MUTED).pack(anchor="w", padx=(24, 0))
        self.caption(box, "YOUR MACROS").pack(anchor="w", pady=(18, 6))
        self.text(box, f"Saved automatically to\n{self.library_path}", 8, MUTED, justify="left").pack(anchor="w")
        self.btn(box, "Done", win.destroy, "primary").pack(anchor="e", pady=(20, 0))
        win.bind("<Escape>", lambda _e: win.destroy())
        self.show_dialog(win)

    # ------------------------------------------------------ global input --
    def _start_input_listeners(self):
        if keyboard is None:
            self.set_status("pynput is missing — run: py -m pip install pynput")
            return
        self.kb_listener = keyboard.Listener(on_press=self._kb_press, on_release=self._kb_release,
                                             win32_event_filter=_kb_filter)
        self.ms_listener = mouse.Listener(on_click=self._ms_click, on_move=self._ms_move,
                                          win32_event_filter=_ms_filter)
        for lst in (self.kb_listener, self.ms_listener):
            lst.daemon = True
            lst.start()

    # These run on pynput's threads: do the minimum, then hand off to Tk.
    def _kb_press(self, k):
        t = time.perf_counter()
        name = key_to_name(k)
        if name is None or name in self.down:   # ignore Windows key auto-repeat
            return
        self.down.add(name)
        self.root.after(0, lambda: self._on_key(name, True, t))

    def _kb_release(self, k):
        t = time.perf_counter()
        name = key_to_name(k)
        if name is None: return
        self.down.discard(name)
        self.root.after(0, lambda: self._on_key(name, False, t))

    def _ms_click(self, x, y, button, pressed):
        t = time.perf_counter()
        name = getattr(button, "name", str(button))
        self.root.after(0, lambda: self._on_click(name, int(x), int(y), pressed, t))

    def _ms_move(self, x, y):
        if not (self.recording and self.settings["record_moves"]): return
        t = time.perf_counter()
        if t - self.last_move < MOVE_INTERVAL: return
        self.last_move = t
        self.root.after(0, lambda: self._rec_add({"type": "mouse_move", "x": int(x), "y": int(y)}, t))

    # These run on the Tk thread.
    def _on_key(self, name, pressed, t):
        if self.capturing:
            if pressed: self._finish_bind(name)
            return
        if name == "f8":
            if pressed: self.toggle_record()
            return
        if name == "f6":
            if pressed and not self.recording: self.toggle_play()
            return
        if self.recording:
            if pressed and name not in self.rec_held:
                self.rec_held.add(name)
                self._rec_add({"type": "key_down", "key": name}, t)
            elif not pressed and name in self.rec_held:
                self.rec_held.discard(name)
                self._rec_add({"type": "key_up", "key": name}, t)
            return
        if pressed: self._trigger_bind(name)
        else: self._release_bind(name)

    def _on_click(self, name, x, y, pressed, t):
        if self.capturing:
            if pressed and name in BINDABLE_BUTTONS: self._finish_bind("mouse_" + name)
            return
        if self.recording:
            if self.settings["record_clicks"]:
                e = {"type": "mouse_down" if pressed else "mouse_up", "button": name}
                if self.settings["click_position"]:
                    e["x"], e["y"] = x, y
                self._rec_add(e, t)
            return
        if name in BINDABLE_BUTTONS:
            if pressed: self._trigger_bind("mouse_" + name)
            else: self._release_bind("mouse_" + name)

    def app_focused(self):
        try:
            return self.root.focus_get() is not None
        except (KeyError, tk.TclError):
            return False

    def _trigger_bind(self, bind):
        # Don't fire while you're typing inside Tink Tonk itself.
        if self.app_focused(): return
        for i, m in enumerate(self.macros):
            if m["bind"] == bind:
                if self.playing: self.stop()
                else: self.play(i, via_bind=bind)
                return

    def _release_bind(self, bind):
        # Letting go of a "Play while held" key always stops it, even if
        # Tink Tonk has focus, so nothing is ever left held down.
        if self.playing and self.hold_bind == bind:
            self.stop()

    # ------------------------------------------------------------ binding --
    def start_bind(self):
        if keyboard is None:
            messagebox.showerror("Dependency missing", "Run: py -m pip install pynput", parent=self.root); return
        if self.recording: self.stop_record()
        self.capturing = True
        self.root.focus_set()
        self.update_bind_ui()
        self.set_status("Press a key, or middle / side mouse button, to bind. Esc cancels.", "bind")

    def cancel_bind(self):
        self.capturing = False
        self.update_bind_ui()
        self.set_status("Binding cancelled.")

    def _finish_bind(self, bind):
        if bind == "esc":
            self.cancel_bind(); return
        if bind in RESERVED_KEYS:
            self.capturing = False
            self.update_bind_ui()
            self.set_status(f"{bind.upper()} is reserved for Tink Tonk (F6 play, F8 record). Pick another key.")
            return
        self.capturing = False
        note = ""
        for i, m in enumerate(self.macros):
            if i != self.cur and m["bind"] == bind:
                m["bind"] = ""
                note = f" (removed from “{m['name']}”)"
        self.macro["bind"] = bind
        self.update_bind_ui()
        self.refresh_macro_list()
        self.schedule_save()
        self.set_status(f"“{self.macro['name']}” bound to {bind_text(bind)}{note}. Press it in-game to play, again to stop.")

    def clear_bind(self):
        if self.capturing: self.capturing = False
        self.macro["bind"] = ""
        self.update_bind_ui()
        self.refresh_macro_list()
        self.schedule_save()
        self.set_status("Binding cleared.")

    # ---------------------------------------------------------- recording --
    def toggle_record(self, from_button=False):
        if self.recording: self.stop_record(from_button)
        else: self.start_record()

    def start_record(self):
        if keyboard is None:
            messagebox.showerror("Dependency missing", "Run: py -m pip install pynput", parent=self.root); return
        if self.playing: self.stop()
        if self.capturing: self.cancel_bind()
        self.recording = True
        self.rec_held = set()
        self.record_last = time.perf_counter()
        self.rec_started = False   # no wait is recorded before your first input
        self.last_move = 0.0
        self.rec_btn.config(text="■  STOP   F8"); self.rec_btn.set_kind("rec_on")
        self.set_status(f"Recording into “{self.macro['name']}”… press F8 to finish.", "record")

    def _rec_add(self, event, at):
        if not self.recording: return
        if self.settings["record_delays"] and self.rec_started:
            d = max(0, round((at - self.record_last) * 1000))
            if d: self.events.append({"type": "delay", "ms": d})
        self.rec_started = True
        self.record_last = max(self.record_last, at)
        self.events.append(event)
        self.refresh(len(self.events) - 1)

    def stop_record(self, from_button=False):
        self.recording = False
        self.rec_btn.config(text="●  REC   F8"); self.rec_btn.set_kind("rec")
        if from_button:
            # Drop the click on the Record button itself (and the delay before it).
            for want in ("mouse_up", "mouse_down"):
                if self.events and self.events[-1]["type"] == want \
                        and self.events[-1].get("button") == "left":
                    self.events.pop()
                    if self.events and self.events[-1]["type"] == "delay": self.events.pop()
        self.changed(len(self.events) - 1 if self.events else None)
        self.set_status("Recording complete.")

    # ----------------------------------------------------------- playback --
    def precise_wait(self, seconds):
        """Sleep most of the delay, then spin the last ~2 ms for accuracy.
        Returns False if Stop was pressed during the wait."""
        end = time.perf_counter() + seconds
        remaining = seconds - SPIN_MARGIN
        if remaining > 0 and self.stop_event.wait(remaining):
            return False
        while time.perf_counter() < end:
            if self.stop_event.is_set(): return False
        return True

    def toggle_play(self):
        if self.playing: self.stop()
        else: self.play(self.cur)

    def play(self, idx, via_bind=None):
        if keyboard is None:
            messagebox.showerror("Dependency missing", "Run: py -m pip install pynput", parent=self.root); return
        if self.recording: self.stop_record()
        if self.playing: return
        m = self.macros[idx]
        safe = self.settings["community_safe"]
        if safe and m["mode"] == "loop":
            self.set_status(f"“{m['name']}” is set to Repeat until stopped, which Community-safe "
                            f"mode doesn't allow. Pick another play mode."); return
        if not m["events"]:
            self.set_status(f"“{m['name']}” is empty. Add or record some events first."); return
        for e in m["events"]:
            raw = e.get("ms")
            if e["type"] == "delay" and isinstance(raw, str) and raw.startswith("$") \
                    and raw[1:] not in self.variables:
                self.set_status(f"“{m['name']}” uses {raw}, which isn't defined. Add it in Variables."); return
        hold = m["mode"] == "hold"
        count = {"hold": 1, "once": 1, "repeat": m["repeat"], "loop": 0}[m["mode"]]
        capped = safe and count > SAFE_MAX_REPEAT
        if capped: count = SAFE_MAX_REPEAT
        self.stop_event.clear()
        self.playing = True
        self.hold_bind = via_bind if hold else None
        if hold and via_bind:
            how = f"while {bind_text(via_bind)} is held"
        elif hold:
            how = "and holding… press Stop or F6 to release"
        else:
            how = "until stopped" if count == 0 else f"×{count}" + (f" (capped at {SAFE_MAX_REPEAT})" if capped else "")
        self.set_status(f"Playing “{m['name']}” {how}", "play")
        threading.Thread(target=self.play_worker,
                         args=(copy.deepcopy(m["events"]), dict(self.variables), count, hold),
                         daemon=True).start()

    def play_worker(self, events, variables, count, hold=False):
        kb, ms = keyboard.Controller(), mouse.Controller()
        held_keys, held_buttons = [], []
        loops = 0
        try:
            while not self.stop_event.is_set() and (count == 0 or loops < count):
                for e in events:
                    if self.stop_event.is_set(): break
                    t = e["type"]
                    if t == "delay":
                        raw = e.get("ms", 0)
                        if isinstance(raw, str) and raw.startswith("$"):
                            delay = variables[raw[1:]]
                        else:
                            delay = int(float(raw))
                        if not self.precise_wait(max(0, delay) / 1000): break
                    elif t in ("key_down", "key_up"):
                        k = name_to_key(e["key"])
                        if t == "key_down":
                            kb.press(k); held_keys.append(k)
                        else:
                            kb.release(k)
                            if k in held_keys: held_keys.remove(k)
                    elif t in ("mouse_down", "mouse_up"):
                        name = e.get("button", "left")
                        b = getattr(mouse.Button, name, None)
                        if b is None:
                            raise ValueError(f"Mouse button '{name}' isn't supported here.")
                        if "x" in e and "y" in e:
                            ms.position = (int(e["x"]), int(e["y"]))
                        if t == "mouse_down":
                            ms.press(b); held_buttons.append(b)
                        else:
                            ms.release(b)
                            if b in held_buttons: held_buttons.remove(b)
                    elif t == "mouse_move":
                        ms.position = (int(e["x"]), int(e["y"]))
                loops += 1
            if hold:
                # Sequence done: keep whatever it pressed held until the key is released.
                self.stop_event.wait()
        except Exception as ex:
            msg = str(ex)
            self.root.after(0, lambda m=msg: messagebox.showerror("Playback error", m, parent=self.root))
        finally:
            for k in held_keys:
                try: kb.release(k)
                except Exception: pass
            for b in held_buttons:
                try: ms.release(b)
                except Exception: pass
            self.playing = False
            self.root.after(0, lambda: self.set_status("Sequence finished." if not self.stop_event.is_set()
                                                       else "Sequence stopped."))

    def stop(self):
        self.stop_event.set()
        if self.playing: self.status_text.set("Stopping sequence…")

    # ------------------------------------------------------ import/export --
    def import_macros(self):
        path = filedialog.askopenfilename(filetypes=[("Macro files", "*.tinktonk *.keyframe *.json"), ("JSON", "*.json"),
                                                     ("All files", "*.*")])
        if not path: return
        try:
            with open(path, "r", encoding="utf-8") as f: data = json.load(f)
            base = os.path.splitext(os.path.basename(path))[0]
            if isinstance(data.get("macros"), list):
                incoming = [normalize_macro(m, base) for m in data["macros"] if isinstance(m, dict)]
            else:   # v0.9 single-macro profile
                incoming = [normalize_macro({"name": base, "events": data.get("events", [])}, base)]
            if not incoming: raise ValueError("No macros found in that file.")
        except Exception as ex:
            messagebox.showerror("Import failed", str(ex), parent=self.root); return
        names = {m["name"] for m in self.macros}
        binds = {m["bind"] for m in self.macros if m["bind"]}
        for m in incoming:
            base_name, n = m["name"], 2
            while m["name"] in names:
                m["name"] = f"{base_name} ({n})"; n += 1
            names.add(m["name"])
            if m["bind"] in binds: m["bind"] = ""   # don't steal an existing key
            elif m["bind"]: binds.add(m["bind"])
        added_vars = 0
        for k, v in (data.get("variables") or {}).items():
            if k not in self.variables and isinstance(v, (int, float)):
                self.variables[k] = int(v); added_vars += 1
        first = len(self.macros)
        self.macros.extend(incoming)
        self.cur = first
        self.load_current_into_ui()
        self.schedule_save()
        self.set_status(f"Imported {len(incoming)} macro(s)" + (f" and {added_vars} variable(s)." if added_vars else "."))

    def export_macro(self):
        m = self.macro
        safe = "".join(c for c in m["name"] if c.isalnum() or c in " -_").strip() or "macro"
        path = filedialog.asksaveasfilename(defaultextension=PROFILE_EXT, initialfile=f"{safe}{PROFILE_EXT}",
                                            filetypes=[("Tink Tonk macro", f"*{PROFILE_EXT}"), ("JSON", "*.json")])
        if not path: return
        used = {e["ms"][1:] for e in m["events"] if e["type"] == "delay" and isinstance(e.get("ms"), str)}
        data = {"app": APP, "version": VERSION, "macros": [m],
                "variables": {k: v for k, v in self.variables.items() if k in used}}
        try:
            with open(path, "w", encoding="utf-8") as f: json.dump(data, f, indent=2)
            self.set_status(f"Exported {os.path.basename(path)}")
        except Exception as ex:
            messagebox.showerror("Export failed", str(ex), parent=self.root)

    # -------------------------------------------------------------- close --
    def close(self):
        self.stop_event.set()
        self.recording = False
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self.save_library()
        if self.timer_boost:
            try: _winmm.timeEndPeriod(1)
            except Exception: pass
        for n in ("kb_listener", "ms_listener"):
            listener = getattr(self, n, None)
            if listener:
                try: listener.stop()
                except Exception: pass
        self.root.destroy()


# --------------------------------------------------------------- startup --

_instance_mutex = None


def single_instance():
    """True if no other copy of the app is running (Windows named mutex)."""
    global _instance_mutex
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except Exception:
        return True
    _instance_mutex = k32.CreateMutexW(None, False, "Local\\TinkTonk_MacroTool")
    return ctypes.get_last_error() != 183   # ERROR_ALREADY_EXISTS


def log_error(exc_type, exc, tb):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(os.path.join(app_dir(), "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n") + text)
    except Exception:
        pass
    return text


def main():
    if not single_instance():
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo(APP, f"{APP} is already running. Check your taskbar.")
        r.destroy()
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass
    root = tk.Tk()
    ico = resource("keyframe.ico")
    if os.path.exists(ico):
        try: root.iconbitmap(default=ico)
        except tk.TclError: pass

    def report(exc_type, exc, tb):
        log_error(exc_type, exc, tb)
        messagebox.showerror(APP, f"Something went wrong:\n{exc}\n\nDetails were saved to:\n"
                                  f"{os.path.join(app_dir(), 'error.log')}")
    root.report_callback_exception = report
    TinkTonkApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(*sys.exc_info())
        raise
