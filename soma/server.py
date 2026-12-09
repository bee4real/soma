"""Soma's local web server. Only listens on this computer (127.0.0.1) and needs a private token."""
from __future__ import annotations

import base64
import json
import mimetypes
import re
import secrets
import socket
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, brain, config, db, library, study

TOKEN = secrets.token_urlsafe(24)
MAX_BODY = 300 * 1024 * 1024
hooks: dict = {}                 # filled in by desktop.py: bubble(on), quit(), quick()
last_seen = {"t": 0.0}

COLORS = ["#2BB3A3", "#E0795B", "#7C8CF8", "#E5B94E", "#C46BD8", "#5DB86A", "#E06C9F", "#4FA3E0"]


class ApiError(Exception):
    def __init__(self, msg: str, code: int = 400):
        super().__init__(msg)
        self.code = code


def _images(items) -> list[tuple[bytes, str]]:
    out = []
    for it in items or []:
        data = it.get("data", "")
        if "," in data[:100]:
            data = data.split(",", 1)[1]
        raw = base64.b64decode(data)
        out.append((raw, brain.mime_of(it.get("name", "image.jpg"), raw)))
    return out


def _int_list(v) -> list[int] | None:
    if not v:
        return None
    return [int(x) for x in v]


# --------------------------------------------------------------------- routes

ROUTES: list[tuple[str, re.Pattern, object]] = []


def route(method: str, pattern: str):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


@route("GET", r"/api/ping")
def ping(h, m, body):
    return {"ok": True, "version": __version__}


@route("GET", r"/api/home")
def home(h, m, body):
    return study.home()


@route("GET", r"/api/settings")
def get_settings(h, m, body):
    return {"settings": dict(config.public(), local_first=brain.local_first()), "home": str(config.HOME), "version": __version__}


@route("POST", r"/api/settings")
def set_settings(h, m, body):
    changes = dict(body)
    for k in ("gemini_key", "openrouter_key", "groq_key"):
        if k in changes and str(changes[k]).startswith("•"):
            changes.pop(k)                       # masked value sent back unchanged
        elif k in changes:
            changes[k] = str(changes[k]).strip()
    s = config.save(changes)
    if "bubble" in changes and hooks.get("bubble"):
        hooks["bubble"](bool(s["bubble"]))
    if ("hotkey_open" in changes or "hotkey_quick" in changes) and hooks.get("hotkeys"):
        hooks["hotkeys"]()
    brain._cache["gemini_models"] = None
    brain._cache["groq_model"] = None
    return {"settings": dict(config.public(), local_first=brain.local_first())}


@route("GET", r"/api/status")
def status(h, m, body):
    return brain.status()


@route("POST", r"/api/test-gemini")
def test_gemini(h, m, body):
    key = (body.get("key") or "").strip() or config.get("gemini_key")
    if not key:
        raise ApiError("Paste your Gemini key first.")
    try:
        model = brain.test_gemini(key)
    except brain.NoBrain as e:
        raise ApiError(str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise ApiError(f"Couldn't reach Google: {e}") from None
    return {"ok": True, "model": model}


@route("POST", r"/api/quit")
def quit_app(h, m, body):
    if hooks.get("quit"):
        threading.Timer(0.3, hooks["quit"]).start()
    return {"ok": True}


@route("POST", r"/api/open")
def open_main(h, m, body):
    if not hooks.get("open"):
        raise ApiError("Not available")
    hooks["open"](int(body.get("course") or 0))
    return {"ok": True}


@route("POST", r"/api/bubble")
def bubble(h, m, body):
    on = bool(body.get("on"))
    config.save({"bubble": on})
    if hooks.get("bubble"):
        hooks["bubble"](on)
    return {"on": on}


@route("GET", r"/api/desktop")
def desktop_get(h, m, body):
    f = hooks.get("startup_get")
    return {"startup": bool(f()) if f else False, "windows": bool(f)}


@route("POST", r"/api/desktop")
def desktop_set(h, m, body):
    if "startup" in body and hooks.get("startup_set"):
        try:
            hooks["startup_set"](bool(body["startup"]))
        except Exception as e:  # noqa: BLE001
            raise ApiError(f"Couldn't change that: {e}") from None
    return desktop_get(h, m, body)


# courses
@route("GET", r"/api/courses")
def list_courses(h, m, body):
    return {"courses": study.home()["courses"]}


@route("POST", r"/api/courses")
def new_course(h, m, body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ApiError("Give the course a name.")
    n = db.one("SELECT COUNT(*) AS n FROM courses")["n"]
    cid = db.run("INSERT INTO courses(name,code,color,exam_date,created,position) VALUES(?,?,?,?,?,?)",
                 (name[:80], (body.get("code") or "").strip()[:30], body.get("color") or COLORS[n % len(COLORS)],
                  (body.get("exam_date") or "")[:10], db.now(), n))
    return db.one("SELECT * FROM courses WHERE id=?", (cid,))


@route("POST", r"/api/courses/(\d+)/update")
def edit_course(h, m, body):
    cid = int(m.group(1))
    for k in ("name", "code", "color", "exam_date", "position", "archived"):
        if k in body:
            db.run(f"UPDATE courses SET {k}=? WHERE id=?", (body[k], cid))
    return db.one("SELECT * FROM courses WHERE id=?", (cid,))


@route("POST", r"/api/courses/(\d+)/delete")
def delete_course(h, m, body):
    cid = int(m.group(1))
    library.delete_course_files(cid)
    for t in ("messages", "quizzes", "results", "cards", "notes", "study_log"):
        db.run(f"DELETE FROM {t} WHERE course_id=?", (cid,))
    db.run("DELETE FROM courses WHERE id=?", (cid,))
    return {"ok": True}


# files
@route("GET", r"/api/courses/(\d+)/files")
def files(h, m, body):
    return {"files": db.q("SELECT id,name,folder,kind,size,status,note,pages,added,source_url FROM files "
                          "WHERE course_id=? ORDER BY folder, name", (int(m.group(1)),))}


@route("POST", r"/api/courses/(\d+)/upload")
def upload(h, m, body):
    cid = int(m.group(1))
    study.course(cid)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query)
    name = (q.get("name") or ["file"])[0]
    folder = (q.get("folder") or [""])[0]
    return library.add_file(cid, name, body, folder)


@route("POST", r"/api/courses/(\d+)/link")
def add_link(h, m, body):
    try:
        return library.add_url(int(m.group(1)), (body.get("url") or "").strip(), body.get("folder", ""))
    except ValueError as e:
        raise ApiError(str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise ApiError(f"Couldn't open that link: {e}") from None


@route("POST", r"/api/courses/(\d+)/note")
def add_text_note(h, m, body):
    text = body.get("text") or ""
    if not text.strip():
        raise ApiError("The note is empty.")
    return library.add_note(int(m.group(1)), body.get("title") or "Note", text, body.get("folder", ""))


@route("POST", r"/api/files/(\d+)/update")
def edit_file(h, m, body):
    fid = int(m.group(1))
    if "folder" in body:
        db.run("UPDATE files SET folder=? WHERE id=?", (str(body["folder"])[:60], fid))
    return db.one("SELECT * FROM files WHERE id=?", (fid,))


@route("POST", r"/api/files/(\d+)/delete")
def del_file(h, m, body):
    library.delete_file(int(m.group(1)))
    return {"ok": True}


@route("POST", r"/api/files/(\d+)/reread")
def reread(h, m, body):
    fid = int(m.group(1))
    db.run("UPDATE files SET status='reading', note='' WHERE id=?", (fid,))
    threading.Thread(target=library.process_file, args=(fid,), daemon=True).start()
    return {"ok": True}


@route("GET", r"/api/files/(\d+)/text")
def file_text(h, m, body):
    return {"text": library.file_text(int(m.group(1)))[:200000]}


# chat and answers
@route("GET", r"/api/courses/(\d+)/messages")
def get_messages(h, m, body):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query)
    return {"messages": study.messages(int(m.group(1)), (q.get("thread") or ["chat"])[0])}


@route("POST", r"/api/courses/(\d+)/messages/clear")
def clear_messages(h, m, body):
    study.clear_chat(int(m.group(1)), body.get("thread") or "chat")
    return {"ok": True}


@route("POST", r"/api/courses/(\d+)/chat")
def chat(h, m, body):
    text = (body.get("text") or "").strip()
    imgs = _images(body.get("images"))
    if not text and not imgs:
        raise ApiError("Type a question first.")
    return study.chat(int(m.group(1)), text or "What does this image show? Explain it.", bool(body.get("web")),
                      imgs, style=body.get("style") or "")


@route("POST", r"/api/courses/(\d+)/answer")
def answer(h, m, body):
    q = (body.get("question") or "").strip()
    imgs = _images(body.get("images"))
    if not q and not imgs:
        raise ApiError("Paste a question or add a photo of it.")
    try:
        marks = max(0, min(100, int(body.get("marks") or 0)))
    except (TypeError, ValueError):
        marks = 0
    return study.answer_question(int(m.group(1)), q, bool(body.get("web", True)), imgs, body.get("voice"),
                                 exam=bool(body.get("exam")), marks=marks)


@route("POST", r"/api/humanize")
def humanize(h, m, body):
    return {"text": study.humanize(body.get("text") or "", body.get("voice"))}


# quizzes
@route("POST", r"/api/courses/(\d+)/quiz")
def make_quiz(h, m, body):
    try:
        return study.make_quiz(int(m.group(1)), body.get("topic") or "", body.get("count") or 10,
                               body.get("types"), body.get("difficulty") or "medium", _int_list(body.get("file_ids")))
    except ValueError as e:
        raise ApiError(str(e)) from None


@route("GET", r"/api/courses/(\d+)/quizzes")
def list_quizzes(h, m, body):
    return {"quizzes": study.quizzes(int(m.group(1)))}


@route("GET", r"/api/quizzes/(\d+)")
def get_quiz(h, m, body):
    qz = db.one("SELECT * FROM quizzes WHERE id=?", (int(m.group(1)),))
    if not qz:
        raise ApiError("Quiz not found", 404)
    qs = db.loads(qz["questions"], [])
    out = {"id": qz["id"], "topic": qz["topic"], "finished": qz["finished"], "questions": [study._hide(q) for q in qs]}
    if qz["finished"]:
        given = db.loads(qz["answers"], {})
        marks = given.get("_marks") or []
        out["review"] = [dict(q, given=given.get(str(i), ""), correct=marks[i] if i < len(marks) else None)
                         for i, q in enumerate(qs)]
        out["score"], out["total"] = qz["score"], qz["total"]
    return out


@route("POST", r"/api/quizzes/(\d+)/grade")
def grade(h, m, body):
    return study.grade_quiz(int(m.group(1)), body.get("answers") or {})


@route("POST", r"/api/quizzes/(\d+)/retry")
def retry(h, m, body):
    try:
        return study.retry_wrong(int(m.group(1)))
    except ValueError as e:
        raise ApiError(str(e)) from None


# flashcards
@route("GET", r"/api/courses/(\d+)/cards")
def list_cards(h, m, body):
    cid = int(m.group(1))
    return {"due": study.due_cards(cid), "all": db.q("SELECT * FROM cards WHERE course_id=? ORDER BY id DESC", (cid,))}


@route("POST", r"/api/courses/(\d+)/cards/generate")
def gen_cards(h, m, body):
    try:
        return {"cards": study.make_cards(int(m.group(1)), body.get("topic") or "", body.get("count") or 15,
                                          _int_list(body.get("file_ids")), body.get("text") or "")}
    except ValueError as e:
        raise ApiError(str(e)) from None


@route("POST", r"/api/courses/(\d+)/cards")
def add_card(h, m, body):
    if not (body.get("front") or "").strip() or not (body.get("back") or "").strip():
        raise ApiError("A card needs a front and a back.")
    return study.add_card(int(m.group(1)), body["front"], body["back"], body.get("topic", ""), body.get("source", "you"))


@route("POST", r"/api/cards/(\d+)/review")
def review(h, m, body):
    return study.review_card(int(m.group(1)), int(body.get("grade", 2)))


@route("POST", r"/api/cards/(\d+)/delete")
def del_card(h, m, body):
    db.run("DELETE FROM cards WHERE id=?", (int(m.group(1)),))
    return {"ok": True}


@route("POST", r"/api/cards/(\d+)/update")
def edit_card(h, m, body):
    cid = int(m.group(1))
    for k in ("front", "back", "topic"):
        if k in body:
            db.run(f"UPDATE cards SET {k}=? WHERE id=?", (body[k], cid))
    return db.one("SELECT * FROM cards WHERE id=?", (cid,))


# summaries
@route("GET", r"/api/courses/(\d+)/notes")
def list_notes(h, m, body):
    return {"notes": db.q("SELECT * FROM notes WHERE course_id=? ORDER BY id DESC", (int(m.group(1)),))}


@route("POST", r"/api/courses/(\d+)/notes")
def make_note(h, m, body):
    try:
        return study.make_note(int(m.group(1)), body.get("kind") or "summary", body.get("topic") or "",
                               _int_list(body.get("file_ids")))
    except ValueError as e:
        raise ApiError(str(e)) from None


@route("POST", r"/api/notes/(\d+)/delete")
def del_note(h, m, body):
    db.run("DELETE FROM notes WHERE id=?", (int(m.group(1)),))
    return {"ok": True}


@route("GET", r"/api/courses/(\d+)/progress")
def progress(h, m, body):
    return study.progress(int(m.group(1)))


@route("POST", r"/api/courses/(\d+)/log")
def add_log(h, m, body):
    study.log(int(m.group(1)), body.get("kind") or "focus", float(body.get("minutes") or 0))
    return {"ok": True}


# --------------------------------------------------------------------- handler

class Handler(BaseHTTPRequestHandler):
    server_version = "Soma"

    def log_message(self, *a):          # keep the console quiet
        pass

    def _send(self, code: int, data: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def _authed(self) -> bool:
        tok = self.headers.get("X-Soma-Token", "")
        if not tok:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            tok = (q.get("t") or [""])[0]
        return secrets.compare_digest(tok, TOKEN)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def _handle(self, method: str):
        path = urllib.parse.urlparse(self.path).path
        if not path.startswith("/api/"):
            return self._static(path)
        # Block other websites from calling Soma through the browser.
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origin and urllib.parse.urlparse(origin).netloc != host:
            return self._json(403, {"error": "Not allowed"})
        if not self._authed():
            return self._json(401, {"error": "Please open Soma from its icon."})
        last_seen["t"] = time.time()
        m_raw = re.match(r"^/api/files/(\d+)/raw$", path)
        if method == "GET" and m_raw:
            return self._raw_file(int(m_raw.group(1)))
        for meth, pat, fn in ROUTES:
            m = pat.match(path)
            if m and meth == method:
                try:
                    body = self._body(path)
                    return self._json(200, fn(self, m, body))
                except ApiError as e:
                    return self._json(e.code, {"error": str(e)})
                except brain.NoBrain as e:
                    return self._json(503, {"error": str(e), "no_brain": True})
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    return self._json(500, {"error": f"Something went wrong: {e}"})
        return self._json(404, {"error": "Not found"})

    def _body(self, path: str):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ApiError("That file is too big (300 MB at most).")
        raw = self.rfile.read(n) if n else b""
        if path.endswith("/upload"):
            return raw
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError("Bad request") from None

    def _raw_file(self, fid: int):
        f = db.one("SELECT * FROM files WHERE id=?", (fid,))
        if not f or not Path(f["path"]).exists():
            return self._json(404, {"error": "File not found"})
        p = Path(f["path"]).resolve()
        if config.COURSES_DIR.resolve() not in p.parents:
            return self._json(403, {"error": "Not allowed"})
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        disp = "inline" if ctype.startswith(("image/", "text/")) or ctype == "application/pdf" else "attachment"
        name = urllib.parse.quote(p.name)
        self._send(200, p.read_bytes(), ctype, {"Content-Disposition": f"{disp}; filename*=UTF-8''{name}"})

    def _static(self, path: str):
        if path in ("/", ""):
            path = "/index.html"
        p = (config.UI_DIR / path.lstrip("/")).resolve()
        if config.UI_DIR.resolve() not in p.parents or not p.is_file():
            return self._send(404, b"Not found", "text/plain")
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._send(200, p.read_bytes(), ctype)


def free_port(preferred: int = 8790) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free port")


def _stable_token() -> str:
    """Keep the same private token across restarts, so a Soma window left open keeps working."""
    f = Path(config.HOME) / ".token"
    try:
        t = f.read_text().strip()
        if len(t) >= 24:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(24)
    try:
        f.write_text(t)
    except OSError:
        pass
    return t


def start(port: int | None = None) -> tuple[ThreadingHTTPServer, str]:
    global TOKEN
    config.ensure_dirs()
    TOKEN = _stable_token()
    db.conn()
    # Files left half-read when Soma last closed: read them again.
    for f in db.q("SELECT id FROM files WHERE status='reading'"):
        threading.Thread(target=library.process_file, args=(f["id"],), daemon=True).start()
    port = port or free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}/#t={TOKEN}"
