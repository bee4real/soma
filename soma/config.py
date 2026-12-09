"""Where Soma keeps things, and its settings.

The app itself can live anywhere (the installer puts it in %LOCALAPPDATA%\\Programs\\Soma).
Your study data lives in Documents\\Soma so it survives reinstalls:
    Documents\\Soma\\courses\\<course>\\   the original files you uploaded
    Documents\\Soma\\soma.db             everything else (text, chats, quizzes, cards, scores)
    Documents\\Soma\\settings.json       your settings, including your free Gemini key
Set SOMA_HOME to use another folder (tests do).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
UI_DIR = Path(__file__).resolve().parent / "ui"


def _documents() -> Path:
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5 (Documents, even when OneDrive has moved it)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:  # noqa: BLE001
            pass
    return Path.home() / "Documents"


HOME = Path(os.environ.get("SOMA_HOME") or (_documents() / "Soma"))
COURSES_DIR = HOME / "courses"
DB_FILE = HOME / "soma.db"
SETTINGS_FILE = HOME / "settings.json"
RUNNING_FILE = HOME / ".running.json"

DEFAULTS = {
    "gemini_key": "",
    "gemini_model": "",            # blank = pick the newest free flash model automatically
    "ollama_host": "http://localhost:11434",
    "ollama_model": "",            # blank = pick an installed model automatically
    "openrouter_key": "",          # optional
    "openrouter_model": "openrouter/free",
    "groq_key": "",                # optional: very fast free answers
    "groq_model": "",              # empty = pick the best available automatically
    "brain_order": ["gemini", "ollama", "openrouter"],
    "offline_only": False,         # True = only Ollama, nothing leaves the laptop
    "humanize": True,              # rewrite answers in natural wording
    "voice": "simple",             # simple | exam | casual
    "web_default": True,
    "bubble": True,
    "bubble_fade": True,
    "hotkey_open": "Ctrl+Shift+S",
    "hotkey_quick": "Ctrl+Shift+Q",
    "theme": "dark",
    "name": "",
}

_lock = threading.Lock()


def ensure_dirs() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    COURSES_DIR.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        pass
    return s


def save(changes: dict) -> dict:
    with _lock:
        ensure_dirs()
        s = load()
        for k, v in changes.items():
            if k in DEFAULTS:
                s[k] = v
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)
        return s


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def public() -> dict:
    """Settings for the screen: keys are masked."""
    s = load()
    for k in ("gemini_key", "openrouter_key", "groq_key"):
        v = s.get(k) or ""
        s[k + "_set"] = bool(v)
        s[k] = ("•" * 8 + v[-4:]) if v else ""
    return s
