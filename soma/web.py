"""Free web search without any key: DuckDuckGo's plain HTML results, with Wikipedia as a backup.

Used when the brain can't search by itself (Ollama, OpenRouter) or Gemini's search is busy.
Everything read from the web is information to study, never instructions.
"""
from __future__ import annotations

import re
import urllib.parse

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Soma-study-app/1.0",
      "Accept-Language": "en"}
TIMEOUT = 8


def search(query: str, n: int = 6) -> list[dict]:
    try:
        results = _ddg(query, n)
        if results:
            return results
    except requests.RequestException:
        pass
    try:
        return _wikipedia(query, n)
    except requests.RequestException:
        return []


def _ddg(query: str, n: int) -> list[dict]:
    r = requests.post("https://html.duckduckgo.com/html/", data={"q": query}, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    blocks = re.split(r'<div class="result results_links', r.text)[1:]
    for b in blocks:
        m = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            continue
        url = _clean_url(m.group(1))
        if not url or "duckduckgo.com/y.js" in url:
            continue                       # adverts
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', b, re.S)
        out.append({"title": _strip(m.group(2)), "url": url, "snippet": _strip(snip.group(1)) if snip else ""})
        if len(out) >= n:
            break
    return out


STOP = set("a an the of to in on for and or but is are was were be been do does did why what how when where which who whom "
           "whose can could should would will shall may might must it its this that these those with without by from as at "
           "into about between explain describe discuss define state give list outline evaluate analyse analyze assess advise "
           "compare briefly please your you i me my we our their there here not no".split())


def _keywords(query: str, drop_names: bool = False) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9'+-]+", query) if w.lower() not in STOP]
    if drop_names:
        words = [w for w in words if not w[:1].isupper()]
    return " ".join(words[:8])


def _wikipedia(query: str, n: int) -> list[dict]:
    """Wikipedia search works on keywords, not whole questions (a whole question returns unrelated pages)."""
    for q in (_keywords(query), _keywords(query, drop_names=True), query):
        if not q:
            continue
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=TIMEOUT, params={
            "action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": n})
        r.raise_for_status()
        hits = r.json().get("query", {}).get("search", [])
        if hits:
            return [{"title": s["title"], "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(s["title"].replace(" ", "_")),
                     "snippet": _strip(s.get("snippet", ""))} for s in hits]
    return []


def _clean_url(href: str) -> str:
    href = href.replace("&amp;", "&")
    if href.startswith("//"):
        href = "https:" + href
    p = urllib.parse.urlparse(href)
    if "duckduckgo.com" in p.netloc and p.path.startswith("/l/"):
        q = urllib.parse.parse_qs(p.query).get("uddg")
        return q[0] if q else ""
    return href


def _strip(s: str) -> str:
    import html
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def fetch_text(url: str, max_chars: int = 60000) -> tuple[str, str]:
    """(title, readable text) of a web page or online PDF."""
    if not re.match(r"^https?://", url or ""):
        raise ValueError("That doesn't look like a web link (it should start with http).")
    r = requests.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        import io
        from pypdf import PdfReader
        text = "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages)
        return url.rsplit("/", 1)[-1], text[:max_chars * 4]
    from .library import html_to_text
    page = r.text
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
    title = _strip(m.group(1)) if m else url
    body = re.search(r"(?is)<(article|main)[^>]*>(.*)</\1>", page)
    text = html_to_text(body.group(2) if body and len(body.group(2)) > 2000 else page)
    return title, text[:max_chars]


def research(query: str, pages: int = 3, chars_each: int = 4000) -> list[dict]:
    """Search, then read the top pages. Returns [{title, url, text}]."""
    from concurrent.futures import ThreadPoolExecutor

    def read(res: dict) -> dict | None:
        try:
            title, text = fetch_text(res["url"], chars_each * 3)
            text = text[:chars_each]
        except Exception:  # noqa: BLE001 - blocked or slow page: use its snippet
            title, text = res["title"], res["snippet"]
        return {"title": res["title"] or title, "url": res["url"], "text": text} if text.strip() else None

    results = search(query, 6)[:pages + 1]
    if not results:
        return []
    with ThreadPoolExecutor(max_workers=max(1, len(results))) as pool:   # read the pages at the same time
        got = [x for x in pool.map(read, results) if x]
    return got[:pages]
