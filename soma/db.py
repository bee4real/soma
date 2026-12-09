"""Soma's local database (SQLite, one file in Documents\\Soma)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT DEFAULT '', color TEXT DEFAULT '#2BB3A3',
    exam_date TEXT DEFAULT '', created REAL, position INTEGER DEFAULT 0, archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, name TEXT NOT NULL, folder TEXT DEFAULT '',
    path TEXT DEFAULT '', kind TEXT DEFAULT '', size INTEGER DEFAULT 0, status TEXT DEFAULT 'reading',
    note TEXT DEFAULT '', pages INTEGER DEFAULT 0, added REAL, source_url TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL, course_id INTEGER NOT NULL,
    page TEXT DEFAULT '', text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS chunks_course ON chunks(course_id);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL,
    sources TEXT DEFAULT '[]', created REAL, thread TEXT DEFAULT 'chat');
CREATE TABLE IF NOT EXISTS quizzes (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, topic TEXT DEFAULT '', settings TEXT DEFAULT '{}',
    questions TEXT NOT NULL, answers TEXT DEFAULT '{}', score REAL, total INTEGER DEFAULT 0,
    created REAL, finished REAL);
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, topic TEXT DEFAULT '', correct INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, front TEXT NOT NULL, back TEXT NOT NULL,
    topic TEXT DEFAULT '', source TEXT DEFAULT '', ease REAL DEFAULT 2.5, interval REAL DEFAULT 0,
    reps INTEGER DEFAULT 0, lapses INTEGER DEFAULT 0, due REAL, created REAL);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, kind TEXT DEFAULT 'summary', title TEXT DEFAULT '',
    text TEXT NOT NULL, created REAL);
CREATE TABLE IF NOT EXISTS study_log (
    id INTEGER PRIMARY KEY, course_id INTEGER, kind TEXT, minutes REAL DEFAULT 0, created REAL);
"""

_local = threading.local()
_init_lock = threading.Lock()
_ready = {"fts": None, "path": None}


def conn() -> sqlite3.Connection:
    path = str(config.DB_FILE)
    c = getattr(_local, "c", None)
    if c is None or getattr(_local, "path", None) != path:
        config.ensure_dirs()
        c = sqlite3.connect(path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        _local.c, _local.path = c, path
        with _init_lock:
            if _ready["path"] != path:
                c.executescript(SCHEMA)
                try:
                    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
                              "text, content='chunks', content_rowid='id', tokenize='porter unicode61')")
                    _ready["fts"] = True
                except sqlite3.OperationalError:
                    _ready["fts"] = False      # this SQLite has no FTS5: plain word search is used
                c.commit()
                _ready["path"] = path
    return c


def has_fts() -> bool:
    conn()
    return bool(_ready["fts"])


def q(sql: str, args=()) -> list[dict]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql: str, args=()) -> dict | None:
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def run(sql: str, args=()) -> int:
    c = conn()
    cur = c.execute(sql, args)
    c.commit()
    return cur.lastrowid


def now() -> float:
    return time.time()


def dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def loads(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default
