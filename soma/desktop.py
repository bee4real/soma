"""Soma as a desktop app: its own window, a floating bubble, and global keyboard shortcuts.

* The bubble is a round Soma icon that stays on top. Click it to open Soma, drag it anywhere
  (it remembers where), right-click for options. It can be switched off in Settings or its menu.
* Ctrl+Shift+S (changeable) opens Soma from any app, even with the bubble off.
* Ctrl+Shift+Q (changeable) opens a small Quick ask box.
* Only one Soma runs at a time: starting it again just brings the window up.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import config, server

ASSETS = config.UI_DIR
STARTUP_NAME = "Soma.lnk"
WIN = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ctl = {"bubble_on": None, "quit": False, "url": "", "hotkey_thread": None}


# ------------------------------------------------------------------ single instance

def running_url() -> str | None:
    try:
        info = json.loads(config.RUNNING_FILE.read_text())
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping", headers={"X-Soma-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=2) as r:
            if r.status == 200:
                return f"http://127.0.0.1:{info['port']}/#t={info['token']}"
    except Exception:  # noqa: BLE001
        pass
    return None


def _remember(port: int) -> None:
    config.RUNNING_FILE.write_text(json.dumps({"port": port, "token": server.TOKEN, "pid": os.getpid()}))


def _forget() -> None:
    try:
        config.RUNNING_FILE.unlink()
    except FileNotFoundError:
        pass


# ------------------------------------------------------------------ windows

def _browser() -> str | None:
    for exe in (shutil.which("msedge"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                shutil.which("chrome"),
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
                r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if exe and Path(exe).exists():
            return exe
    return None


def _profile_dir() -> str:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Soma" / "window"
    base.mkdir(parents=True, exist_ok=True)
    return str(base)


def _find_window(title: str) -> int:
    """The handle of Soma's open window with this exact title, or 0."""
    if not WIN:
        return 0
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == title:
                found.append(hwnd)
                return False
        return True
    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def _focus(hwnd: int) -> None:
    import ctypes
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)          # SW_RESTORE
    # Windows only lets the active app steal focus; a tiny Alt press lifts that rule.
    u.keybd_event(0x12, 0, 0, 0)
    u.keybd_event(0x12, 0, 2, 0)
    u.SetForegroundWindow(hwnd)


def open_window(url: str | None = None, quick: bool = False) -> None:
    url = url or ctl["url"]
    title = "Soma · Quick ask" if quick else "Soma"
    hwnd = _find_window(title)
    if hwnd:
        _focus(hwnd)
        return
    exe = _browser()
    if not exe:
        webbrowser.open(url + ("&quick=1" if quick else ""))
        return
    args = [exe, f"--user-data-dir={_profile_dir()}", "--no-first-run", "--no-default-browser-check",
            "--disable-features=Translate"]
    if quick:
        x, y = _quick_position()
        args += [f"--app={url}&quick=1", "--window-size=460,560", f"--window-position={x},{y}"]
    else:
        args += [f"--app={url}", "--window-size=1320,860"]
    subprocess.Popen(args, creationflags=NO_WINDOW)


def _quick_position() -> tuple[int, int]:
    if WIN:
        try:
            import ctypes
            u = ctypes.windll.user32
            return max(0, u.GetSystemMetrics(0) - 500), max(0, u.GetSystemMetrics(1) - 640)
        except Exception:  # noqa: BLE001
            pass
    return 100, 100


# ------------------------------------------------------------------ start with Windows, shortcuts

def _startup_folder() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def starts_with_windows() -> bool:
    return WIN and (_startup_folder() / STARTUP_NAME).exists()


def _pythonw() -> str:
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def make_shortcut(link: Path, args: str) -> None:
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SOMA_LNK);"
          "$s.TargetPath=$env:SOMA_EXE;$s.Arguments=$env:SOMA_ARGS;$s.WorkingDirectory=$env:SOMA_DIR;"
          "$s.IconLocation=$env:SOMA_ICON;$s.Description='Soma study app';$s.Save()")
    env = dict(os.environ, SOMA_LNK=str(link), SOMA_EXE=_pythonw(), SOMA_ARGS=f'"{config.APP_DIR / "run.py"}" {args}'.strip(),
               SOMA_DIR=str(config.APP_DIR), SOMA_ICON=str(ASSETS / "soma-aurora.ico"))
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   env=env, check=True, creationflags=NO_WINDOW)


def set_start_with_windows(on: bool) -> None:
    if not WIN:
        return
    link = _startup_folder() / STARTUP_NAME
    if on:
        make_shortcut(link, "--startup")
    elif link.exists():
        link.unlink()


# ------------------------------------------------------------------ global shortcuts

MODS = {"ctrl": 0x2, "control": 0x2, "shift": 0x4, "alt": 0x1, "win": 0x8}
NAMED_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "home": 0x24, "end": 0x23,
              "insert": 0x2D, "pageup": 0x21, "pagedown": 0x22, "`": 0xC0, ";": 0xBA, "/": 0xBF, ".": 0xBE, ",": 0xBC}


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """'Ctrl+Shift+S' -> (modifiers, virtual key). None if it can't be read."""
    parts = [p.strip().lower() for p in (text or "").replace("-", "+").split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods, key = 0, parts[-1]
    for p in parts[:-1]:
        if p not in MODS:
            return None
        mods |= MODS[p]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x6F + int(key[1:])
    elif key in NAMED_KEYS:
        vk = NAMED_KEYS[key]
    else:
        return None
    return mods | 0x4000, vk          # MOD_NOREPEAT


def _hotkey_loop() -> None:
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    ctl["hotkey_tid"] = kernel32.GetCurrentThreadId()
    WM_HOTKEY, WM_APP_RELOAD = 0x0312, 0x8001

    def register():
        user32.UnregisterHotKey(None, 1)
        user32.UnregisterHotKey(None, 2)
        s = config.load()
        problems = []
        for hid, key in ((1, "hotkey_open"), (2, "hotkey_quick")):
            hk = parse_hotkey(s.get(key, ""))
            if hk and not user32.RegisterHotKey(None, hid, hk[0], hk[1]):
                problems.append(s.get(key))
        ctl["hotkey_problems"] = problems

    register()
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            threading.Thread(target=open_window, kwargs={"quick": msg.wParam == 2}, daemon=True).start()
        elif msg.message == WM_APP_RELOAD:
            register()


def start_hotkeys() -> None:
    if not WIN:
        return
    t = threading.Thread(target=_hotkey_loop, daemon=True)
    t.start()
    ctl["hotkey_thread"] = t


def reload_hotkeys() -> None:
    if WIN and ctl.get("hotkey_tid"):
        import ctypes
        ctypes.windll.user32.PostThreadMessageW(ctl["hotkey_tid"], 0x8001, 0, 0)


# ------------------------------------------------------------------ bubble

class _Layered:
    """Paints the bubble with smooth see-through edges (a Windows layered window)."""

    def __init__(self, hwnd: int, size: int):
        import ctypes
        from ctypes import wintypes as w
        self.c, self.size = ctypes, size
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.hwnd = u, hwnd
        vp = ctypes.c_void_p
        u.GetDC.restype = vp
        u.GetDC.argtypes = [vp]
        g.CreateCompatibleDC.restype = vp
        g.CreateCompatibleDC.argtypes = [vp]
        g.CreateDIBSection.restype = vp
        g.CreateDIBSection.argtypes = [vp, vp, w.UINT, ctypes.POINTER(vp), vp, w.DWORD]
        g.SelectObject.restype = vp
        g.SelectObject.argtypes = [vp, vp]
        get_long = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        set_long = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get_long.restype = ctypes.c_ssize_t
        get_long.argtypes = [vp, ctypes.c_int]
        set_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [vp, ctypes.c_int, ctypes.c_ssize_t]
        set_long(hwnd, -20, get_long(hwnd, -20) | 0x00080000 | 0x00000080)   # WS_EX_LAYERED | WS_EX_TOOLWINDOW

        class BIH(ctypes.Structure):
            _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG), ("biPlanes", w.WORD),
                        ("biBitCount", w.WORD), ("biCompression", w.DWORD), ("biSizeImage", w.DWORD),
                        ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG), ("biClrUsed", w.DWORD),
                        ("biClrImportant", w.DWORD)]

        class BLEND(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]
        self.BLEND = BLEND
        bmi = BIH(ctypes.sizeof(BIH), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
        self.screen = u.GetDC(None)
        self.mem = g.CreateCompatibleDC(self.screen)
        self.bits = vp()
        bmp = g.CreateDIBSection(self.mem, ctypes.byref(bmi), 0, ctypes.byref(self.bits), None, 0)
        if not bmp or not self.bits:
            raise OSError("no bubble bitmap")
        g.SelectObject(self.mem, bmp)
        u.UpdateLayeredWindow.argtypes = [vp, vp, vp, ctypes.POINTER(w.SIZE), vp, ctypes.POINTER(w.POINT),
                                          w.DWORD, ctypes.POINTER(BLEND), w.DWORD]
        self.sz, self.src = w.SIZE(size, size), w.POINT(0, 0)

    def paint(self, frame: bytes, alpha: float) -> bool:
        self.c.memmove(self.bits, frame, len(frame))
        blend = self.BLEND(0, 0, max(0, min(255, int(alpha * 255))), 1)
        return bool(self.u.UpdateLayeredWindow(self.hwnd, self.screen, None, self.c.byref(self.sz), self.mem,
                                               self.c.byref(self.src), 0, self.c.byref(blend), 2))


def load_frames() -> tuple[int, dict[str, bytes]]:
    """bubble.bin: size, then premultiplied BGRA frames named idle, hover, attention."""
    import struct
    import zlib
    raw = zlib.decompress((ASSETS / "bubble.bin").read_bytes())
    size, n = struct.unpack("<HH", raw[:4])
    frames, pos, names = {}, 4, ("idle", "hover", "attention")
    for i in range(n):
        frames[names[i]] = raw[pos:pos + size * size * 4]
        pos += size * size * 4
    return size, frames


def _bubble_pos(sw: int, sh: int, size: int) -> tuple[int, int]:
    s = _bubble_state()
    x, y = s.get("x"), s.get("y")
    if isinstance(x, int) and isinstance(y, int) and 0 <= x < sw - 20 and 0 <= y < sh - 20:
        return x, y
    return sw - size - 18, int(sh * 0.70)


def _bubble_state() -> dict:
    try:
        return json.loads((config.HOME / "bubble.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}


def _save_bubble_state(**ch) -> None:
    s = _bubble_state()
    s.update(ch)
    (config.HOME / "bubble.json").write_text(json.dumps(s))


def due_count() -> int:
    try:
        from . import db
        return db.one("SELECT COUNT(*) AS n FROM cards WHERE due<=?", (time.time(),))["n"]
    except Exception:  # noqa: BLE001
        return 0


def run_bubble(quit_all) -> None:
    import tkinter as tk
    REST, IDLE_SECONDS = 0.72, 6
    try:
        SIZE, frames = load_frames()
    except Exception:  # noqa: BLE001
        SIZE, frames = 72, {}
    KEY = "#010203"
    root = tk.Tk()
    root.title("Soma bubble")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=KEY)
    try:
        root.iconbitmap(str(ASSETS / "soma.ico"))
    except tk.TclError:
        pass
    x, y = _bubble_pos(root.winfo_screenwidth(), root.winfo_screenheight(), SIZE)
    root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
    canvas = tk.Canvas(root, width=SIZE, height=SIZE, bg=KEY, highlightthickness=0, bd=0, cursor="hand2")
    canvas.pack()
    root.update_idletasks()

    layer = None
    if frames and WIN:
        try:
            layer = _Layered(int(root.wm_frame(), 16), SIZE)
            if not layer.paint(frames["idle"], REST):
                layer = None
        except Exception:  # noqa: BLE001
            layer = None
    img = img_hover = item = None
    if layer is None:                      # simple fallback: a picture with a see-through colour
        try:
            root.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        img = tk.PhotoImage(file=str(ASSETS / "bubble.png"))
        img_hover = tk.PhotoImage(file=str(ASSETS / "bubble_hover.png"))
        item = canvas.create_image(SIZE // 2, SIZE // 2, image=img)

    st = {"alpha": REST, "target": REST, "pos": root.winfo_pointerxy(), "still": time.time(), "hover": False,
          "due": 0, "shown": True, "painted": None}

    def set_alpha(a):
        if layer is None:
            try:
                root.attributes("-alpha", max(0.05, min(1.0, a)))
            except tk.TclError:
                pass

    def frame_name():
        return "hover" if st["hover"] else ("attention" if st["due"] else "idle")

    def tick():
        if ctl["quit"]:
            root.destroy()
            return
        want = bool(ctl["bubble_on"])
        if want != st["shown"]:
            st["shown"] = want
            if want:
                root.deiconify()
                root.attributes("-topmost", True)
                st["painted"] = None
            else:
                root.withdraw()
        if not st["shown"]:
            root.after(400, tick)
            return
        now = time.time()
        try:
            pos = root.winfo_pointerxy()
        except tk.TclError:
            pos = st["pos"]
        fade = config.get("bubble_fade")
        if pos != st["pos"]:
            st.update(pos=pos, still=now)
            if not st["hover"]:
                st["target"] = REST
        elif fade and not st["hover"] and now - st["still"] > IDLE_SECONDS:
            st["target"] = 0.14
        a, t = st["alpha"], st["target"]
        changed = abs(a - t) > 0.01
        if changed:
            a = a + (t - a) * 0.2 if abs(t - a) > 0.03 else t
            st["alpha"] = a
            set_alpha(a)
        name = frame_name()
        if layer is not None and (changed or st["painted"] != name):
            layer.paint(frames.get(name) or frames["idle"], a)
            st["painted"] = name
        elif item is not None and st["painted"] != name:
            canvas.itemconfig(item, image=img_hover if st["hover"] else img)
            st["painted"] = name
        root.after(30 if changed else 200, tick)

    def check_due():
        st["due"] = due_count()
        root.after(60_000, check_due)

    def enter(_):
        st["hover"] = True
        st["target"] = 1.0

    def leave(_):
        st["hover"] = False
        st["target"] = REST

    drag = {"x": 0, "y": 0, "moved": False}

    def press(e):
        drag.update(x=e.x, y=e.y, moved=False)

    def move(e):
        if abs(e.x - drag["x"]) + abs(e.y - drag["y"]) > 3:
            drag["moved"] = True
        root.geometry(f"+{root.winfo_x() + e.x - drag['x']}+{root.winfo_y() + e.y - drag['y']}")

    def release(_):
        if drag["moved"]:
            _save_bubble_state(x=root.winfo_x(), y=root.winfo_y())
        else:
            threading.Thread(target=open_window, daemon=True).start()

    menu = tk.Menu(root, tearoff=0, bg="#181C1F", fg="#E8ECEA", activebackground="#2BB3A3",
                   activeforeground="#062A26", bd=0, font=("Segoe UI", 10))
    startup_var = tk.BooleanVar(value=starts_with_windows())
    fade_var = tk.BooleanVar(value=bool(config.get("bubble_fade")))

    def toggle_startup():
        try:
            set_start_with_windows(startup_var.get())
        except Exception:  # noqa: BLE001
            startup_var.set(starts_with_windows())

    def hide():
        config.save({"bubble": False})
        ctl["bubble_on"] = False

    s = config.load()
    menu.add_command(label="", state="disabled")
    menu.add_command(label="Open Soma", command=lambda: threading.Thread(target=open_window, daemon=True).start())
    menu.add_command(label=f"Quick ask   ({s.get('hotkey_quick')})",
                     command=lambda: threading.Thread(target=open_window, kwargs={"quick": True}, daemon=True).start())
    menu.add_separator()
    menu.add_checkbutton(label="Start with Windows", variable=startup_var, command=toggle_startup)
    menu.add_checkbutton(label="Fade when the mouse is still", variable=fade_var,
                         command=lambda: config.save({"bubble_fade": fade_var.get()}))
    menu.add_command(label="Hide bubble (turn on again in Settings)", command=hide)
    menu.add_command(label="Quit Soma", command=quit_all)

    def popup(e):
        startup_var.set(starts_with_windows())
        n = st["due"]
        menu.entryconfigure(0, label=f"{n} flashcard{'s' if n != 1 else ''} due" if n else "No flashcards due")
        menu.tk_popup(e.x_root, e.y_root)

    canvas.bind("<Enter>", enter)
    canvas.bind("<Leave>", leave)
    canvas.bind("<ButtonPress-1>", press)
    canvas.bind("<B1-Motion>", move)
    canvas.bind("<ButtonRelease-1>", release)
    canvas.bind("<Button-3>", popup)

    def keep_on_top():
        if st["shown"]:
            root.attributes("-topmost", True)
        root.after(5000, keep_on_top)

    set_alpha(REST)
    if not ctl["bubble_on"]:
        root.withdraw()
        st["shown"] = False
    root.after(200, tick)
    root.after(1500, check_due)
    keep_on_top()
    root.mainloop()


# ------------------------------------------------------------------ main

def main(argv: list[str]) -> None:
    startup = "--startup" in argv
    config.ensure_dirs()
    url = running_url()
    if url:                                   # already running: just show the window
        if not startup:
            ctl["url"] = url
            open_window(url)
        return
    srv, url = server.start()
    ctl["url"] = url
    _remember(srv.server_address[1])
    ctl["bubble_on"] = bool(config.get("bubble"))

    def quit_all():
        ctl["quit"] = True
        _forget()
        try:
            srv.shutdown()
        finally:
            os._exit(0)

    def set_bubble(on: bool):
        ctl["bubble_on"] = on

    def open_course(course_id: int):
        threading.Thread(target=open_window, args=(url + (f"&course={course_id}" if course_id else ""),), daemon=True).start()

    server.hooks.update(open=open_course, quit=quit_all, bubble=set_bubble, hotkeys=reload_hotkeys,
                        startup_get=starts_with_windows, startup_set=set_start_with_windows)
    if "--server" in argv:
        print("Soma is running at", url)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            quit_all()
    start_hotkeys()
    if not startup:
        open_window(url)
    try:
        run_bubble(quit_all)
    except ImportError:
        pass
    # No bubble (no tkinter, or it closed): keep running so the shortcuts still work.
    while not ctl["quit"]:
        time.sleep(1)
    quit_all()
