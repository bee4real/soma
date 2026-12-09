import io
import json
import time
import urllib.request

import pytest

from soma import brain, config, db, library, server, study, desktop


def make_course(name="Statistics", exam=""):
    return db.run("INSERT INTO courses(name,exam_date,created) VALUES(?,?,?)", (name, exam, time.time()))


STATS = ("Hypothesis testing. A Type I error is rejecting a true null hypothesis. Its probability is alpha, "
         "the significance level. A Type II error is failing to reject a false null hypothesis. The p-value is the "
         "probability of data at least as extreme as observed if the null is true.")


def test_text_upload_is_indexed_and_searchable():
    cid = make_course()
    f = library.add_file(cid, "week3.txt", STATS.encode(), "Week 3", background=False)
    assert f["status"] == "ready"
    hits = library.search(cid, "What is a Type I error?")
    assert hits and "Type I error" in hits[0]["text"]
    assert library.search(cid, "photosynthesis chloroplast") == []


def test_pdf_docx_pptx_extraction():
    import docx
    from pptx import Presentation
    from pptx.util import Inches
    cid = make_course()
    d = docx.Document()
    d.add_paragraph("Central limit theorem: sample means are approximately normal.")
    b = io.BytesIO(); d.save(b)
    f = library.add_file(cid, "notes.docx", b.getvalue(), background=False)
    assert f["status"] == "ready" and f["kind"] == "word"
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Confidence intervals"
    s.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1)).text_frame.text = "Estimate plus or minus margin of error"
    b = io.BytesIO(); prs.save(b)
    f = library.add_file(cid, "lecture.pptx", b.getvalue(), background=False)
    assert f["status"] == "ready" and f["pages"] == 1
    assert library.search(cid, "margin of error")[0]["page"] == "slide 1"
    # a tiny real PDF
    from pypdf import PdfWriter
    w = PdfWriter(); w.add_blank_page(200, 200); b = io.BytesIO(); w.write(b)
    f = library.add_file(cid, "blank.pdf", b.getvalue(), background=False)
    assert f["status"] in ("empty", "ready")


def test_delete_file_removes_passages():
    cid = make_course()
    f = library.add_file(cid, "a.txt", STATS.encode(), background=False)
    library.delete_file(f["id"])
    assert library.search(cid, "Type I error") == []
    assert db.q("SELECT * FROM chunks") == []


def test_chunking_overlaps_and_covers_everything():
    words = [f"w{i}" for i in range(1000)]
    parts = library.chunk(" ".join(words), words=200, overlap=30)
    assert len(parts) == 5
    assert parts[1].split()[0] == "w170"
    assert parts[-1].split()[-1] == "w999"


def test_chat_cites_course_and_saves(fake_brain):
    config.save({"gemini_key": "k"})                 # a cloud brain: the natural-voice rewrite runs
    cid = make_course()
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    r = study.chat(cid, "What is a Type I error?", web=True)
    assert r["text"].startswith("Rewritten:")                      # natural-voice rewrite ran
    kinds = {s["kind"] for s in r["sources"]}
    assert kinds == {"course", "web"}
    assert "COURSE PASSAGES" in fake_brain.calls[0]["prompt"] and fake_brain.calls[0]["web"]
    assert len(study.messages(cid)) == 2


def test_humanize_off_and_safety_net(fake_brain):
    cid = make_course()
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    config.save({"humanize": False})
    r = study.answer_question(cid, "Define a Type I error", use_web=False)
    assert not r["text"].startswith("Rewritten") and r["from_course"]
    # a rewrite that loses most of the text is rejected
    import soma.study as st
    orig = brain.ask
    brain.ask = lambda *a, **k: {"text": "short", "sources": []}
    try:
        assert st.humanize("x" * 500) == "x" * 500
    finally:
        brain.ask = orig


def test_quiz_flow_and_progress(fake_brain):
    cid = make_course(exam=time.strftime("%Y-%m-%d", time.localtime(time.time() + 5 * 86400)))
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    qz = study.make_quiz(cid, topic="hypothesis testing", count=3, types=["mcq", "tf", "short"])
    assert len(qz["questions"]) == 3 and "answer" not in qz["questions"][0]
    r = study.grade_quiz(qz["id"], {"0": "Rejecting a true null", "1": "False", "2": "the significance level"})
    assert r["score"] == 2 and [x["correct"] for x in r["results"]] == [True, False, True]
    retry = study.retry_wrong(qz["id"])
    assert len(retry["questions"]) == 1
    p = study.progress(cid)
    assert p["exam"]["days"] == 5
    assert {t["topic"] for t in p["topics"]} == {"Hypothesis tests", "p-values"}
    h = study.home()
    assert any("exam in 5 days" in t["text"] for t in h["today"])


def test_local_brain_is_lighter(fake_brain):
    config.save({"gemini_key": ""})                  # Ollama only
    assert brain.local_first()
    cid = make_course()
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    r = study.chat(cid, "What is a Type I error?")
    assert not r["text"].startswith("Rewritten")    # rewrite skipped to stay quick
    qz = study.make_quiz(cid, count=7)
    assert 1 <= len(qz["questions"]) <= 7
    assert all(len(c["prompt"]) < 12000 for c in fake_brain.calls)


def test_case_studies_get_structured_prompt(fake_brain):
    cid = make_course("BUS 2010")
    library.add_file(cid, "law.txt", b"Offer and acceptance form a contract. Carlill v Carbolic Smoke Ball Co.", background=False)
    case = ("Read the following case study. " + "Jane runs a shop and placed an advert offering a reward. " * 15 +
            "Advise Jane on whether a contract was formed. (10 marks)")
    assert study.is_case_study(case) and not study.is_case_study("What is an offer?")
    study.answer_question(cid, case, use_web=False)
    assert "IRAC" in fake_brain.calls[0]["system"] and "own heading" in fake_brain.calls[0]["system"]


def test_made_up_citations_are_removed():
    t = "Fact [S1]. Other [S7]. Web [W1] and [W3]."
    assert study.clean_cites(t, 2, 1) == "Fact [S1]. Other. Web [W1] and."


def test_option_matching_variants():
    opts = ["Mitosis", "Meiosis", "Binary fission", "Budding"]
    assert study._matches_option("B", "Meiosis", opts)
    assert study._matches_option("Meiosis", "B) Meiosis", opts)
    assert not study._matches_option("Mitosis", "Meiosis", opts)
    assert not study._matches_option("", "Meiosis", opts)


def test_flashcards_spaced_repetition(fake_brain):
    cid = make_course()
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    cards = study.make_cards(cid, count=2)
    assert len(cards) == 2 and len(study.due_cards(cid)) == 2
    c = study.review_card(cards[0]["id"], 2)                   # Good
    assert c["interval"] == 1 and c["due"] > time.time() + 80000
    c = study.review_card(cards[0]["id"], 2)
    assert c["interval"] == 4
    c = study.review_card(cards[0]["id"], 0)                   # Again
    assert c["reps"] == 0 and c["lapses"] == 1 and c["due"] < time.time() + 700
    assert len(study.due_cards(cid)) == 1


def test_summaries(fake_brain):
    cid = make_course()
    library.add_file(cid, "week3.txt", STATS.encode(), background=False)
    n = study.make_note(cid, "cheatsheet")
    assert n["title"].startswith("Cheat sheet") and n["text"]


def test_no_brain_message(monkeypatch):
    config.save({"gemini_key": "", "ollama_host": "http://127.0.0.1:9", "openrouter_key": ""})
    with pytest.raises(brain.NoBrain) as e:
        brain.ask("hi")
    assert "Settings" in str(e.value)


def test_gemini_request_shape(monkeypatch):
    sent = {}

    class R:
        status_code = 200
        def __init__(self, data): self._d = data; self.text = json.dumps(data)
        def json(self): return self._d
        def raise_for_status(self): pass

    def fake_get(url, **k):
        return R({"models": [{"name": "models/gemini-9.0-flash", "supportedGenerationMethods": ["generateContent"]},
                             {"name": "models/gemini-9.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                             {"name": "models/text-embedding-9", "supportedGenerationMethods": ["embedContent"]}]})

    def fake_post(url, json=None, **k):
        sent["url"], sent["body"] = url, json
        return R({"candidates": [{"content": {"parts": [{"text": "Answer"}]},
                                  "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://x.org", "title": "X"}}]}}]})
    import requests
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(requests, "post", fake_post)
    config.save({"gemini_key": "k", "brain_order": ["gemini"]})
    brain._cache["gemini_models"] = None
    out = brain.ask("Q", system="S", images=[(b"\x89PNGxx", "image/png")], web=True)
    assert "gemini-9.0-flash:" in sent["url"]
    assert sent["body"]["tools"] == [{"google_search": {}}]
    assert sent["body"]["contents"][-1]["parts"][1]["inline_data"]["mime_type"] == "image/png"
    assert out["sources"] == [{"title": "X", "url": "https://x.org"}] and out["brain"] == "gemini"


def test_hotkey_parsing():
    assert desktop.parse_hotkey("Ctrl+Shift+S") == (0x2 | 0x4 | 0x4000, ord("S"))
    assert desktop.parse_hotkey("alt+F2") == (0x1 | 0x4000, 0x71)
    assert desktop.parse_hotkey("S") is None
    assert desktop.parse_hotkey("Ctrl+Banana") is None


def test_bubble_frames_load():
    size, frames = desktop.load_frames()
    assert size == 52 and set(frames) == {"idle", "hover", "attention"}
    assert all(len(f) == size * size * 4 for f in frames.values())


# ------------------------------------------------------------------ server

@pytest.fixture
def srv():
    s, url = server.start(port=0)
    base = url.split("/#")[0]
    yield base
    s.shutdown()


def call(base, path, body=None, token=True, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method="POST" if data is not None else "GET")
    if token:
        req.add_header("X-Soma-Token", server.TOKEN)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_server_needs_token_and_blocks_other_sites(srv):
    assert call(srv, "/api/home", token=False)[0] == 401
    assert call(srv, "/api/home", headers={"Origin": "https://evil.example"})[0] == 403
    assert call(srv, "/api/home")[0] == 200
    with urllib.request.urlopen(srv + "/") as r:
        assert b"Soma" in r.read()
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(srv + "/../soma.db")


def test_server_end_to_end(srv, fake_brain):
    code, c = call(srv, "/api/courses", {"name": "Biology", "exam_date": "2030-01-01"})
    assert code == 200
    cid = c["id"]
    code, f = call(srv, f"/api/courses/{cid}/upload?name=cells.txt&folder=Week%201",
                   raw=b"Mitochondria are the powerhouse of the cell. They make ATP through respiration.")
    assert code == 200
    for _ in range(50):
        files = call(srv, f"/api/courses/{cid}/files")[1]["files"]
        if files[0]["status"] != "reading":
            break
        time.sleep(0.1)
    assert files[0]["status"] == "ready" and files[0]["folder"] == "Week 1"
    code, r = call(srv, f"/api/courses/{cid}/chat", {"text": "What do mitochondria do?", "web": False})
    assert code == 200 and r["sources"][0]["file"] == "cells.txt"
    code, q = call(srv, f"/api/courses/{cid}/quiz", {"topic": "cells", "count": 3, "types": ["mcq"]})
    assert code == 200
    code, g = call(srv, f"/api/quizzes/{q['id']}/grade", {"answers": {"0": "Rejecting a true null"}})
    assert code == 200 and g["total"] == 3
    code, past = call(srv, f"/api/quizzes/{q['id']}")
    assert past["review"][0]["given"] == "Rejecting a true null"
    code, cards = call(srv, f"/api/courses/{cid}/cards/generate", {"count": 2})
    assert code == 200 and len(cards["cards"]) == 2
    code, a = call(srv, f"/api/courses/{cid}/answer", {"question": "Why ATP?", "web": True})
    assert code == 200 and a["from_web"]
    code, s = call(srv, "/api/settings", {"gemini_key": "AIzaSECRET1234", "voice": "exam"})
    assert s["settings"]["gemini_key"].endswith("1234") and "SECRET" not in s["settings"]["gemini_key"]
    assert config.get("gemini_key") == "AIzaSECRET1234"
    code, s = call(srv, "/api/settings", {"gemini_key": s["settings"]["gemini_key"]})     # masked value ignored
    assert config.get("gemini_key") == "AIzaSECRET1234"
    code, p = call(srv, f"/api/courses/{cid}/progress")
    assert code == 200
    code, _ = call(srv, f"/api/courses/{cid}/delete", {})
    assert code == 200 and call(srv, "/api/home")[1]["courses"] == []


def test_server_reports_missing_brain(srv):
    config.save({"gemini_key": "", "ollama_host": "http://127.0.0.1:9"})
    cid = call(srv, "/api/courses", {"name": "X"})[1]["id"]
    code, r = call(srv, f"/api/courses/{cid}/chat", {"text": "hi"})
    assert code == 503 and r["no_brain"]


def test_grouped_citations_are_split_and_checked():
    assert study.clean_cites("a [S1, S2] b [S1; W3]", 2, 1) == "a [S1][S2] b [S1]"


def test_case_study_web_query_uses_the_question():
    from soma import brain
    q = brain._web_query("Bakery Ltd makes bread. " * 30 + "Advise the owner whether to accept the order. (10 marks)")
    assert q.startswith("Advise the owner") and "marks" not in q and len(q) <= 200


def test_token_survives_restart(home):
    from soma import server
    a = server._stable_token()
    assert a == server._stable_token() and len(a) >= 24


def test_long_rewrite_is_split_and_keeps_order(monkeypatch):
    from soma import brain
    seen = []
    def fake(prompt, system="", **kw):
        seen.append(getattr(brain._mode, "quick", False))
        return {"text": prompt.replace("Para", "Line"), "sources": []}
    monkeypatch.setattr(brain, "ask", fake)
    monkeypatch.setattr(brain, "local_first", lambda: False)
    text = "\n\n".join(f"## Part {i}\n\nPara {i} [S1] " + "word " * 240 for i in range(5))
    out = study.humanize(text)
    assert len(seen) >= 3 and all(seen)
    assert [l for l in out.splitlines() if l.startswith("##")] == [f"## Part {i}" for i in range(5)]
    assert "Para" not in out


def test_quick_mode_turns_thinking_down_and_falls_back(monkeypatch):
    from soma import brain
    bodies = []
    class R:
        def __init__(self, code): self.status_code, self.text = code, ""
        def json(self): return {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
    def post(url, headers=None, json=None, timeout=None):
        bodies.append(__import__("copy").deepcopy(json))
        return R(400 if "thinkingConfig" in (json.get("generationConfig") or {}) else 200)
    monkeypatch.setattr(brain.requests, "post", post)
    monkeypatch.setattr(brain, "_gemini_models", lambda key: ["gemini-3-flash"])
    with brain.quick():
        out = brain._gemini({"gemini_key": "k"}, "x", "", [], False, False, [], None)
    assert out["text"] == "hi"
    assert [b["generationConfig"].get("thinkingConfig") for b in bodies] == [
        {"thinkingBudget": 0}, {"thinkingLevel": "minimal"}, {"thinkingLevel": "low"}, None]
    assert brain._thinking("gemini-3-flash") == {}


def test_openrouter_backup_goes_before_laptop_model(home, monkeypatch):
    from soma import brain, config
    config.save({"openrouter_key": "k", "brain_order": ["gemini", "ollama", "openrouter"]})
    called = []
    def fake(name):
        def f(*a):
            called.append(name)
            if name == "gemini":
                raise brain.NoBrain("used up")
            return {"text": "ok", "sources": []}
        return f
    monkeypatch.setattr(brain, "BRAINS", {n: fake(n) for n in ("gemini", "ollama", "openrouter")})
    assert brain.ask("hi")["brain"] == "openrouter" and called == ["gemini", "openrouter"]


def test_exam_answer_layout_and_marks(fake_brain):
    cid = make_course("Forensics")
    study.answer_question(cid, "Explain chain of custody.", use_web=False, exam=True, marks=10)
    sysmsg = fake_brain.calls[0]["system"]
    assert "model exam answer" in sysmsg and "10 marks" in sysmsg and "Key point" not in sysmsg.split("No 'Key point'")[0][-200:]
    fake_brain.calls.clear()
    study.answer_question(cid, "Explain chain of custody.", use_web=False)
    assert "model exam answer" not in fake_brain.calls[0]["system"]


def test_groq_goes_first_for_text_but_not_photos(home, monkeypatch):
    from soma import brain, config
    config.save({"groq_key": "g", "gemini_key": "k"})
    called = []
    def fake(name):
        def f(*a):
            called.append(name)
            return {"text": "ok", "sources": []}
        return f
    monkeypatch.setattr(brain, "BRAINS", {n: fake(n) for n in ("gemini", "ollama", "openrouter", "groq")})
    assert brain.ask("hi")["brain"] == "groq"
    assert brain.ask("hi", images=[(b"x", "image/png")])["brain"] == "gemini"
    assert config.public()["groq_key"].startswith("•")


def test_exam_answers_skip_the_rewrite(fake_brain, monkeypatch):
    from soma import config
    called = []
    monkeypatch.setattr(study, "humanize", lambda t, v=None: called.append(1) or t)
    config.save({"humanize": True})
    cid = make_course("Forensics")
    study.answer_question(cid, "Explain hashing.", use_web=False, exam=True, marks=5)
    assert not called
    study.answer_question(cid, "Explain hashing.", use_web=False)
    assert called


def test_local_first_follows_keys(monkeypatch):
    from soma import brain, config
    base = {"offline_only": False, "brain_order": ["gemini", "ollama", "openrouter"],
            "gemini_key": "", "openrouter_key": "", "groq_key": ""}
    def use(**kw):
        monkeypatch.setattr(config, "load", lambda: {**base, **kw})
    use(); assert brain.local_first() is True
    use(gemini_key="k"); assert brain.local_first() is False
    use(openrouter_key="k"); assert brain.local_first() is False
    use(groq_key="k"); assert brain.local_first() is False
    use(groq_key="k", offline_only=True); assert brain.local_first() is True
