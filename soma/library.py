"""Course materials: save uploads, pull out their text, cut it into passages, and search them."""
from __future__ import annotations

import html
import io
import re
import shutil
import threading
import traceback
from pathlib import Path

from . import config, db

TEXT_KINDS = {".txt", ".md", ".csv", ".json", ".py", ".java", ".c", ".cpp", ".js", ".html", ".htm", ".rtf", ".tex"}
IMAGE_KINDS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic"}
DOC_KINDS = {".pdf", ".docx", ".pptx"} | TEXT_KINDS | IMAGE_KINDS
MAX_SCANNED_PAGES = 40          # scanned PDF pages read by the AI per file
CHUNK_WORDS = 220

STOP = set("""a an the and or but if then else of to in on at by for with from as is are was were be been being
this that these those it its into about over under what which who whom whose when where why how do does did
can could should would will shall may might must not no yes i you he she we they me my your our their them
there here than so such very just also any some all each more most other only own same too s t don
explain tell give show define describe discuss please""".split())


def kind_of(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext == ".docx":
        return "word"
    if ext == ".pptx":
        return "slides"
    if ext in IMAGE_KINDS:
        return "image"
    if ext in TEXT_KINDS:
        return "text"
    return "other"


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name).name).strip(" .") or "file"
    return name[:120]


def course_dir(course_id: int) -> Path:
    d = config.COURSES_DIR / str(course_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ upload

def add_file(course_id: int, name: str, data: bytes, folder: str = "", background: bool = True) -> dict:
    name = safe_name(name)
    d = course_dir(course_id)
    path = d / name
    stem, ext, i = path.stem, path.suffix, 1
    while path.exists():
        i += 1
        path = d / f"{stem} ({i}){ext}"
    path.write_bytes(data)
    fid = db.run("INSERT INTO files(course_id,name,folder,path,kind,size,status,added) VALUES(?,?,?,?,?,?,?,?)",
                 (course_id, path.name, folder.strip()[:60], str(path), kind_of(path.name), len(data), "reading", db.now()))
    if background:
        threading.Thread(target=process_file, args=(fid,), daemon=True).start()
    else:
        process_file(fid)
    return db.one("SELECT * FROM files WHERE id=?", (fid,))


def add_url(course_id: int, url: str, folder: str = "") -> dict:
    from . import web
    title, text = web.fetch_text(url)
    name = safe_name((title or url)[:80]) + ".txt"
    f = add_file(course_id, name, text.encode("utf-8"), folder, background=False)
    db.run("UPDATE files SET source_url=? WHERE id=?", (url, f["id"]))
    return db.one("SELECT * FROM files WHERE id=?", (f["id"],))


def add_note(course_id: int, title: str, text: str, folder: str = "") -> dict:
    return add_file(course_id, safe_name(title or "Note") + ".txt", text.encode("utf-8"), folder, background=False)


def delete_file(fid: int) -> None:
    f = db.one("SELECT * FROM files WHERE id=?", (fid,))
    if not f:
        return
    _remove_chunks(fid)
    db.run("DELETE FROM files WHERE id=?", (fid,))
    try:
        Path(f["path"]).unlink()
    except OSError:
        pass


def delete_course_files(course_id: int) -> None:
    for f in db.q("SELECT id FROM files WHERE course_id=?", (course_id,)):
        _remove_chunks(f["id"])
    db.run("DELETE FROM files WHERE course_id=?", (course_id,))
    shutil.rmtree(config.COURSES_DIR / str(course_id), ignore_errors=True)


def _remove_chunks(fid: int) -> None:
    if db.has_fts():
        for r in db.q("SELECT id, text FROM chunks WHERE file_id=?", (fid,)):
            db.run("INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES('delete', ?, ?)", (r["id"], r["text"]))
    db.run("DELETE FROM chunks WHERE file_id=?", (fid,))


# ---------------------------------------------------------------- extract

def process_file(fid: int) -> None:
    f = db.one("SELECT * FROM files WHERE id=?", (fid,))
    if not f:
        return
    try:
        pages, note = extract(Path(f["path"]), f["kind"])
        _remove_chunks(fid)
        n = 0
        for label, text in pages:
            for piece in chunk(text):
                cid = db.run("INSERT INTO chunks(file_id,course_id,page,text) VALUES(?,?,?,?)",
                             (fid, f["course_id"], str(label), piece))
                if db.has_fts():
                    db.run("INSERT INTO chunks_fts(rowid, text) VALUES(?,?)", (cid, piece))
                n += 1
        status = "ready" if n else "empty"
        if not n and not note:
            note = "No readable text found in this file."
        db.run("UPDATE files SET status=?, note=?, pages=? WHERE id=?", (status, note, len(pages), fid))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        db.run("UPDATE files SET status='error', note=? WHERE id=?", (str(e)[:300], fid))


def extract(path: Path, kind: str) -> tuple[list[tuple[str, str]], str]:
    """Returns [(page label, text)], and a note for the screen."""
    data = path.read_bytes()
    if kind == "pdf":
        return _pdf(data)
    if kind == "word":
        return _docx(data), ""
    if kind == "slides":
        return _pptx(data), ""
    if kind == "image":
        from . import brain
        try:
            text = brain.read_image(data, path.name)
            return [("image", text)], "Read by AI"
        except brain.NoBrain as e:
            return [], f"Saved. Add a Gemini key or Ollama vision model to read images ({e})."
    if kind == "text":
        text = data.decode("utf-8", errors="replace")
        if path.suffix.lower() in (".html", ".htm"):
            text = html_to_text(text)
        return [("", text)], ""
    return [], "Saved, but Soma can't read this file type yet."


def _pdf(data: bytes) -> tuple[list[tuple[str, str]], str]:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    pages, scanned = [], []
    for i, p in enumerate(reader.pages, 1):
        try:
            t = p.extract_text() or ""
        except Exception:  # noqa: BLE001
            t = ""
        if len(t.strip()) < 25:
            scanned.append(i)
        pages.append((f"p.{i}", t))
    note = ""
    if scanned:
        read = _read_scanned(data, scanned[:MAX_SCANNED_PAGES])
        for i, t in read.items():
            pages[i - 1] = (f"p.{i}", t)
        if read:
            note = f"{len(read)} scanned page{'s' if len(read) != 1 else ''} read by AI"
        elif len(scanned) == len(pages):
            note = "This looks like a scanned PDF. Add a Gemini key so Soma can read it."
        if len(scanned) > MAX_SCANNED_PAGES and read:
            note += f" (first {MAX_SCANNED_PAGES} only)"
    return [(lbl, t) for lbl, t in pages if t.strip()], note


def _read_scanned(data: bytes, page_numbers: list[int]) -> dict[int, str]:
    from . import brain
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return {}
    out = {}
    try:
        pdf = pdfium.PdfDocument(data)
        for n in page_numbers:
            img = pdf[n - 1].render(scale=1.6).to_pil()
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=80)
            try:
                out[n] = brain.read_image(buf.getvalue(), f"page {n}.jpg", transcribe=True)
            except brain.NoBrain:
                break
    except Exception:  # noqa: BLE001 - pillow missing or odd PDF: keep what we have
        traceback.print_exc()
    return out


def _docx(data: bytes) -> list[tuple[str, str]]:
    import docx
    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return [("", "\n".join(parts))]


def _pptx(data: bytes) -> list[tuple[str, str]]:
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        bits = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                bits.append(shape.text_frame.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    bits.append(" | ".join(c.text.strip() for c in row.cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                bits.append("Notes: " + notes)
        if bits:
            out.append((f"slide {i}", "\n".join(bits)))
    return out


def html_to_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>|</tr>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


def chunk(text: str, words: int = CHUNK_WORDS, overlap: int = 30) -> list[str]:
    """Cut text into passages of about `words` words, each starting with the last few words of the one before."""
    w = (text or "").split()
    if not w:
        return []
    out, i = [], 0
    while i < len(w):
        out.append(" ".join(w[max(0, i - overlap if i else 0):i + words]))
        i += words
    return out


# ------------------------------------------------------------------ search

def keywords(question: str) -> list[str]:
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", question.lower())
    out = []
    for w in words:
        w = w.strip("'-")
        if len(w) > 1 and w not in STOP and w not in out:
            out.append(w)
    return out[:24]


def search(course_id: int, question: str, k: int = 8, file_ids: list[int] | None = None) -> list[dict]:
    """The passages from this course that best match the question, best first."""
    words = keywords(question)
    if not words:
        return []
    file_filter, args = "", []
    if file_ids:
        file_filter = f" AND c.file_id IN ({','.join('?' * len(file_ids))})"
        args = [int(x) for x in file_ids]
    if db.has_fts():
        match = " OR ".join('"' + w.replace('"', "") + '"' for w in words)
        sql = ("SELECT c.id, c.text, c.page, c.file_id, f.name AS file, bm25(chunks_fts) AS rank "
               "FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid JOIN files f ON f.id = c.file_id "
               f"WHERE chunks_fts MATCH ? AND c.course_id = ?{file_filter} ORDER BY rank LIMIT ?")
        try:
            return db.q(sql, [match, course_id, *args, k])
        except Exception:  # noqa: BLE001
            pass
    rows = db.q("SELECT c.id, c.text, c.page, c.file_id, f.name AS file FROM chunks c JOIN files f ON f.id=c.file_id "
                f"WHERE c.course_id=?{file_filter}", [course_id, *args])
    for r in rows:
        low = r["text"].lower()
        r["rank"] = -sum(low.count(w) for w in words)
    rows = [r for r in rows if r["rank"] < 0]
    return sorted(rows, key=lambda r: r["rank"])[:k]


def sample(course_id: int, k: int = 12, file_ids: list[int] | None = None) -> list[dict]:
    """Passages spread evenly through the course (for quizzes and summaries without a topic)."""
    file_filter, args = "", []
    if file_ids:
        file_filter = f" AND c.file_id IN ({','.join('?' * len(file_ids))})"
        args = [int(x) for x in file_ids]
    rows = db.q("SELECT c.id, c.text, c.page, c.file_id, f.name AS file FROM chunks c JOIN files f ON f.id=c.file_id "
                f"WHERE c.course_id=?{file_filter} ORDER BY c.id", [course_id, *args])
    if len(rows) <= k:
        return rows
    step = len(rows) / k
    return [rows[int(i * step)] for i in range(k)]


def all_text(course_id: int, file_ids: list[int] | None = None, limit_words: int = 60000) -> list[dict]:
    rows = sample(course_id, 10 ** 6, file_ids)
    out, n = [], 0
    for r in rows:
        n += len(r["text"].split())
        if n > limit_words:
            break
        out.append(r)
    return out


def file_text(fid: int) -> str:
    return "\n\n".join(r["text"] for r in db.q("SELECT text FROM chunks WHERE file_id=? ORDER BY id", (fid,)))
