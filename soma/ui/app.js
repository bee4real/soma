/* Soma: the app screen. Plain JavaScript, no build step. */
"use strict";

// ---------------------------------------------------------------- basics
const params = new URLSearchParams(location.hash.slice(1));
const TOKEN = params.get("t") || sessionStorage.getItem("soma-token") || "";
if (TOKEN) sessionStorage.setItem("soma-token", TOKEN);
const QUICK = params.get("quick") === "1";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { home: null, settings: null, course: null, tool: "chat", tab: "home", sources: [], pendingImages: [] };

async function api(path, body, opts = {}) {
  const init = { method: body === undefined ? "GET" : "POST", headers: { "X-Soma-Token": TOKEN } };
  if (body instanceof Blob || body instanceof ArrayBuffer) init.body = body;
  else if (body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(body); }
  let r;
  try { r = await fetch(path, init); }
  catch (e) { throw new Error("Soma's background service isn't running. Open Soma from its icon again."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const err = new Error(data.error || `Error ${r.status}`); err.noBrain = data.no_brain; throw err; }
  return data;
}

function toast(msg, err = false, ms = 4200) {
  const t = document.createElement("div");
  t.className = "toast" + (err ? " err" : "");
  t.textContent = msg;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), err ? ms * 1.6 : ms);
}
function fail(e) {
  toast(e.message || String(e), true);
  if (e.noBrain) setTimeout(() => toast("Tip: open Settings (gear, top right) to connect a free AI brain."), 600);
}

function modal(html, wide = false) {
  $("#modalBody").innerHTML = html;
  $(".modal-card").classList.toggle("wide", wide);
  $("#modal").hidden = false;
  return $("#modalBody");
}
function closeModal() { $("#modal").hidden = true; $("#modalBody").innerHTML = ""; }
$("#modal").addEventListener("click", e => { if (e.target.id === "modal" || e.target.classList.contains("modal-x")) closeModal(); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("#modal").hidden) closeModal(); });

const spinner = (text = "Thinking") => `<span class="loading"><span class="spinner"></span>${esc(text)}<span class="dots"></span></span>`;
const when = ts => { const d = new Date(ts * 1000); return d.toLocaleDateString(undefined, { day: "numeric", month: "short" }) + " " + d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }); };
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

// ---------------------------------------------------------------- markdown (small and safe)
function md(src) {
  const blocks = [];
  let s = String(src || "").replace(/```(\w*)\n?([\s\S]*?)```/g, (_, l, code) => { blocks.push(`<pre><code>${esc(code.replace(/\n$/, ""))}</code></pre>`); return `\u0000${blocks.length - 1}\u0000`; });
  const inline = t => esc(t)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[S(\d+)\]/g, '<span class="cite" data-s="$1">S$1</span>')
    .replace(/\[W(\d+)\]/g, '<span class="cite web" data-w="$1">W$1</span>');
  const lines = s.split("\n");
  let out = "", list = null, para = [], table = [];
  const flushPara = () => { if (para.length) { out += `<p>${para.map(inline).join("<br>")}</p>`; para = []; } };
  const flushList = () => { if (list) { out += `</${list}>`; list = null; } };
  const flushTable = () => {
    if (!table.length) return;
    const rows = table.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r)).map(r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => inline(c.trim())));
    out += "<table>" + rows.map((r, i) => "<tr>" + r.map(c => i ? `<td>${c}</td>` : `<th>${c}</th>`).join("") + "</tr>").join("") + "</table>";
    table = [];
  };
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    let m;
    if (/^\u0000\d+\u0000$/.test(line.trim())) { flushPara(); flushList(); flushTable(); out += blocks[+line.trim().slice(1, -1)]; continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) { flushPara(); flushList(); table.push(line); continue; } else flushTable();
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { flushPara(); flushList(); out += `<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`; continue; }
    if ((m = line.match(/^\s*[-*•]\s+(.*)/))) { flushPara(); if (list !== "ul") { flushList(); out += "<ul>"; list = "ul"; } out += `<li>${inline(m[1])}</li>`; continue; }
    if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { flushPara(); if (list !== "ol") { flushList(); out += "<ol>"; list = "ol"; } out += `<li>${inline(m[1])}</li>`; continue; }
    if ((m = line.match(/^>\s?(.*)/))) { flushPara(); flushList(); out += `<blockquote>${inline(m[1])}</blockquote>`; continue; }
    if (!line.trim()) { flushPara(); flushList(); continue; }
    flushList(); para.push(line);
  }
  flushPara(); flushList(); flushTable();
  return out;
}

// ---------------------------------------------------------------- icons
const I = {
  chat: '<path d="M4 5h16v11H8l-4 4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
  materials: '<path d="M4 4h6l2 2h8v13H4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
  quiz: '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.5v.7M12 17h.01" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
  cards: '<rect x="3" y="6" width="14" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M7 3h12a2 2 0 0 1 2 2v10" fill="none" stroke="currentColor" stroke-width="1.8"/>',
  answer: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
  notes: '<path d="M6 3h9l4 4v14H6z M9 11h7M9 15h7M9 7h4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
  progress: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
};
const icon = n => `<svg viewBox="0 0 24 24">${I[n]}</svg>`;
const TOOLS = [["chat", "Chat"], ["materials", "Materials"], ["quiz", "Quiz"], ["cards", "Flashcards"], ["answer", "Answer a question"], ["notes", "Summaries"], ["progress", "Progress"]];

// ---------------------------------------------------------------- shell
async function loadHome() { state.home = await api("/api/home"); renderTabs(); return state.home; }

function renderTabs() {
  const h = state.home;
  const tabs = [`<button class="tab ${state.tab === "home" ? "active" : ""}" data-tab="home">Home</button>`];
  for (const c of h.courses) tabs.push(`<button class="tab ${state.tab === c.id ? "active" : ""}" data-tab="${c.id}"><span class="dot" style="background:${esc(c.color)};color:${esc(c.color)}"></span>${esc(c.name)}</button>`);
  tabs.push(`<button class="tab add" id="addCourse" title="New course">+</button>`);
  $("#tabs").innerHTML = tabs.join("");
  $$("#tabs .tab[data-tab]").forEach(b => b.onclick = () => openTab(b.dataset.tab === "home" ? "home" : +b.dataset.tab));
  $("#addCourse").onclick = newCourse;
  const c = h.courses.find(c => c.id === state.tab);
  const pill = $("#examPill");
  if (c && c.exam) {
    const d = c.exam.days;
    pill.hidden = false;
    pill.textContent = d < 0 ? "Exam passed" : d === 0 ? "Exam today" : d === 1 ? "Exam tomorrow" : `Exam in ${d} days`;
    pill.classList.toggle("soon", d >= 0 && d <= 7);
  } else pill.hidden = true;
}

async function openTab(tab, tool) {
  state.tab = tab;
  if (tab === "home") { renderTabs(); return renderHome(); }
  if (tab === "settings") { renderTabs(); return renderSettings(); }
  state.course = state.home.courses.find(c => c.id === tab);
  if (!state.course) { await loadHome(); state.course = state.home.courses.find(c => c.id === tab); }
  if (tool) state.tool = tool;
  renderTabs();
  renderCourse();
}

$("#settingsBtn").onclick = () => openTab("settings");

// ---------------------------------------------------------------- home
async function renderHome() {
  const h = await loadHome();
  const st = state.settings || (await api("/api/settings")).settings;
  state.settings = st;
  let status = null;
  if (!st.gemini_key_set && !st.openrouter_key_set && !st.groq_key_set) { try { status = await api("/api/status"); } catch (e) { } }
  const needBrain = !st.gemini_key_set && !st.openrouter_key_set && !st.groq_key_set && !(status && status.ollama && status.ollama.running);
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  $("#main").innerHTML = `<div class="page"><div class="page-narrow stack">
    <div><h1>${greet}${h.name ? ", " + esc(h.name) : ""}</h1><div class="muted">${h.courses.length ? "Pick a course to study, or start with today's list." : "Add your first course to get started."}</div></div>
    ${needBrain ? `<div class="banner"><b>Connect a free AI brain to start.</b> Soma needs a free Google Gemini key (takes 1 minute, no card) or Ollama on this laptop. <button class="btn small primary" id="goSettings">Set it up</button></div>` : ""}
    ${h.today.length ? `<div class="card"><h2>Today</h2><ul class="today">${h.today.map((t, i) => `<li data-i="${i}">${esc(t.text)} <span class="muted">→</span></li>`).join("")}</ul></div>` : ""}
    <div class="grid">
      ${h.courses.map(c => `<div class="card course-card" data-id="${c.id}" style="${esc(meshStyle(c.color))}">
        <div class="name">${esc(c.name)}</div><div class="muted small">${esc(c.code || "")}</div>
        <div class="stats"><span><b>${c.files}</b> files</span><span><b>${c.due}</b> cards due</span>
        ${c.exam ? `<span><b>${c.exam.days < 0 ? "done" : c.exam.days}</b>${c.exam.days < 0 ? "" : " days to exam"}</span>` : ""}
        ${c.last_quiz ? `<span>last quiz <b>${Math.round(100 * c.last_quiz.score / Math.max(1, c.last_quiz.total))}%</b></span>` : ""}</div></div>`).join("")}
      <div class="card new-card" id="newCard">+ New course</div>
    </div>
    <div class="muted small">Shortcuts: <kbd>${esc(st.hotkey_open)}</kbd> opens Soma from anywhere · <kbd>${esc(st.hotkey_quick)}</kbd> quick ask</div>
  </div></div>`;
  $$(".course-card").forEach(el => el.onclick = () => openTab(+el.dataset.id));
  $("#newCard").onclick = newCourse;
  if ($("#goSettings")) $("#goSettings").onclick = () => openTab("settings");
  $$(".today li").forEach(li => li.onclick = () => { const t = h.today[+li.dataset.i]; openTab(t.course_id, t.tool); });
}

const COLORS = ["#F283AF", "#7A4DE0", "#4B5BE0", "#E0603A", "#C43670", "#2FA39A", "#F3A57A", "#A98AF0"];
// aurora mesh presets: a course colour picks base + two companion blobs
const MESH = {
  "#F283AF": ["#2A0F22", "#F3A57A", "#8B4DE0"], "#C43670": ["#2A0F22", "#F3A57A", "#8B4DE0"],
  "#7A4DE0": ["#1C1030", "#F283AF", "#5A3AC0"], "#A98AF0": ["#1C1030", "#F283AF", "#5A3AC0"],
  "#4B5BE0": ["#141035", "#A98AF0", "#6A4FE8"], "#E0603A": ["#2A120E", "#F283AF", "#B8452E"],
  "#F3A57A": ["#2A120E", "#F283AF", "#C43670"], "#2FA39A": ["#0E1F24", "#7A4DE0", "#4B5BE0"],
};
const meshStyle = c => { const m = MESH[(c || "").toUpperCase()] || ["#1C1030", "#F283AF", "#7A4DE0"]; return `--c:${c || "#F283AF"};--base:${m[0]};--c2:${m[1]};--c3:${m[2]}`; };
function courseForm(c = {}) {
  const color = c.color || COLORS[(state.home?.courses.length || 0) % COLORS.length];
  return `<label class="field"><span>Course name</span><input type="text" id="cName" value="${esc(c.name || "")}" placeholder="e.g. Statistics"></label>
    <div class="row"><label class="field grow"><span>Course code (optional)</span><input type="text" id="cCode" value="${esc(c.code || "")}" placeholder="e.g. STA 2030"></label>
    <label class="field grow"><span>Exam date (optional)</span><input type="date" id="cExam" value="${esc(c.exam_date || "")}"></label></div>
    <label class="field"><span>Colour</span><div class="row" id="cColors">${COLORS.map(x => `<button class="chip swatch ${x === color ? "on" : ""}" data-c="${x}" style="width:32px;height:32px;padding:0;border:0;background:radial-gradient(circle at 30% 30%, ${x}, ${(MESH[x]||[x])[0]})"></button>`).join("")}</div></label>`;
}
function readCourseForm(root) {
  return { name: $("#cName", root).value.trim(), code: $("#cCode", root).value.trim(), exam_date: $("#cExam", root).value, color: ($(".chip.on", root) || {}).dataset?.c };
}
function wireColors(root) { $$("#cColors .chip", root).forEach(b => b.onclick = () => { $$("#cColors .chip", root).forEach(x => x.classList.remove("on")); b.classList.add("on"); }); }

function newCourse() {
  const m = modal(`<h2>New course</h2>${courseForm()}<div class="row" style="justify-content:flex-end"><button class="btn primary" id="cSave">Create course</button></div>`);
  wireColors(m); $("#cName").focus();
  const save = async () => {
    const f = readCourseForm(m);
    if (!f.name) return toast("Give the course a name.", true);
    try { const c = await api("/api/courses", f); closeModal(); await loadHome(); openTab(c.id, "materials"); toast("Course created. Now add your notes, slides and past papers."); }
    catch (e) { fail(e); }
  };
  $("#cSave").onclick = save;
  $("#cName").onkeydown = e => { if (e.key === "Enter") save(); };
}

function editCourse() {
  const c = state.course;
  const m = modal(`<h2>Course settings</h2>${courseForm(c)}<div class="row" style="justify-content:space-between">
    <button class="btn danger ghost" id="cDel">Delete course</button><button class="btn primary" id="cSave">Save</button></div>`);
  wireColors(m);
  $("#cSave").onclick = async () => { try { await api(`/api/courses/${c.id}/update`, readCourseForm(m)); closeModal(); await loadHome(); openTab(c.id); } catch (e) { fail(e); } };
  $("#cDel").onclick = async () => {
    $("#cDel").outerHTML = `<span class="row"><span class="small">Delete <b>${esc(c.name)}</b> and all its files, cards and quizzes?</span><button class="btn danger small" id="cDel2">Yes, delete</button></span>`;
    $("#cDel2").onclick = async () => { try { await api(`/api/courses/${c.id}/delete`, {}); closeModal(); await loadHome(); openTab("home"); toast("Course deleted."); } catch (e) { fail(e); } };
  };
}

// ---------------------------------------------------------------- course shell
function renderCourse() {
  const c = state.course;
  $("#main").innerHTML = `<div class="course"><nav class="tools">
      ${TOOLS.map(([k, l]) => `<button class="tool ${state.tool === k ? "active" : ""}" data-tool="${k}">${icon(k)}<span>${l}</span>${k === "cards" && c.due ? `<span class="badge">${c.due}</span>` : ""}</button>`).join("")}
      <div class="spacer"></div>
      <button class="tool" id="courseSettings">${icon("edit")}<span>Course settings</span></button>
    </nav><section class="work" id="work"></section></div>`;
  $$(".tool[data-tool]").forEach(b => b.onclick = () => { state.tool = b.dataset.tool; renderCourse(); });
  $("#courseSettings").onclick = editCourse;
  ({ chat: toolChat, materials: toolMaterials, quiz: toolQuiz, cards: toolCards, answer: toolAnswer, notes: toolNotes, progress: toolProgress })[state.tool]();
}

// ---------------------------------------------------------------- images (attach, paste, drop)
function readImage(file) {
  return new Promise((res, rej) => {
    if (!file.type.startsWith("image/")) return rej(new Error("Only photos and images can be attached here. Add documents in Materials."));
    if (file.size > 15e6) return rej(new Error("That image is too large (15 MB max)."));
    const r = new FileReader();
    r.onload = () => res({ name: file.name || "photo.png", data: r.result });
    r.onerror = () => rej(r.error);
    r.readAsDataURL(file);
  });
}
function imageInput(holder, onChange) {
  const draw = () => {
    holder.innerHTML = state.pendingImages.map((im, i) => `<div class="thumb"><img src="${im.data}" alt=""><button data-i="${i}" title="Remove">×</button></div>`).join("");
    $$("button", holder).forEach(b => b.onclick = () => { state.pendingImages.splice(+b.dataset.i, 1); draw(); onChange && onChange(); });
    onChange && onChange();
  };
  const add = async files => { for (const f of files) { try { state.pendingImages.push(await readImage(f)); } catch (e) { fail(e); } } draw(); };
  draw();
  return add;
}
function pickFiles(accept, multiple = true) {
  return new Promise(res => {
    const i = document.createElement("input");
    i.type = "file"; i.accept = accept; i.multiple = multiple;
    i.onchange = () => res([...i.files]);
    i.click();
  });
}

// ---------------------------------------------------------------- chat
async function toolChat() {
  const c = state.course;
  state.pendingImages = [];
  $("#work").innerHTML = `<div class="chat"><div class="chat-main">
      <div class="msgs" id="msgs"></div>
      <div class="composer"><div class="composer-box">
        <div class="thumbs" id="thumbs"></div>
        <textarea id="q" rows="1" placeholder="Ask about ${esc(c.name)}…  (Enter to send, Shift+Enter for a new line, Ctrl+V to paste a photo)"></textarea>
        <div class="row"><div class="row">
          <button class="chip" id="attach" title="Attach a photo">📎 Photo</button>
          <label class="switch small" title="Let Soma search the internet too"><input type="checkbox" id="web" ${state.settings?.web_default ? "checked" : ""}><span class="track"></span>Search the web</label>
        </div><div class="row"><button class="btn ghost small" id="clear" title="Clear this chat">Clear</button><button class="btn primary" id="send">Send</button></div></div>
      </div></div>
    </div><aside class="sources" id="sources"><h3>Sources</h3><div class="muted small">The notes and web pages each answer used will show here. Click one to open it.</div></aside></div>`;
  const msgs = $("#msgs");
  const addImgs = imageInput($("#thumbs"));
  $("#attach").onclick = async () => addImgs(await pickFiles("image/*"));
  const q = $("#q");
  q.addEventListener("paste", e => { const f = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith("image/")); if (f.length) { e.preventDefault(); addImgs(f); } });
  $(".composer-box").addEventListener("dragover", e => e.preventDefault());
  $(".composer-box").addEventListener("drop", e => { e.preventDefault(); addImgs([...e.dataTransfer.files]); });
  q.addEventListener("input", () => { q.style.height = "auto"; q.style.height = Math.min(200, q.scrollHeight) + "px"; });
  q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  $("#send").onclick = () => send();
  $("#clear").onclick = async () => { await api(`/api/courses/${c.id}/messages/clear`, { thread: "chat" }); toolChat(); };

  const draw = list => {
    if (!list.length) {
      msgs.innerHTML = `<div class="empty"><div class="big">💬</div><div>Ask anything about <b>${esc(c.name)}</b>.<br>Answers come from your uploaded materials first, with the file and page.</div>
        <div class="suggest">${["Summarise the main topics", "What are the key formulas?", "Explain the hardest concept simply", "What might come up in the exam?"].map(s => `<button class="chip">${s}</button>`).join("")}</div></div>`;
      $$(".suggest .chip", msgs).forEach(b => b.onclick = () => { q.value = b.textContent; send(); });
      return;
    }
    msgs.innerHTML = list.map(m => msgHtml(m)).join("");
    wireMsgs(msgs, list);
    msgs.scrollTop = msgs.scrollHeight;
  };
  let list = [];
  try { list = (await api(`/api/courses/${c.id}/messages?thread=chat`)).messages; } catch (e) { fail(e); }
  draw(list);
  const lastA = [...list].reverse().find(m => m.role === "assistant");
  if (lastA) showSources(lastA.sources);

  async function send(style) {
    const text = q.value.trim();
    if (!text && !state.pendingImages.length && !style) return;
    const body = { text: style ? (list.filter(m => m.role === "user").slice(-1)[0]?.text || "") : text, web: $("#web").checked, images: state.pendingImages, style };
    if (style) body.text = `${{ simpler: "Explain that more simply", example: "Give me a worked example of that", steps: "Break that into steps" }[style]}: ${body.text}`;
    list.push({ role: "user", text: body.text + (state.pendingImages.length ? " [photo attached]" : "") });
    q.value = ""; q.style.height = "auto"; state.pendingImages = []; addImgs([]);
    draw(list);
    msgs.insertAdjacentHTML("beforeend", `<div class="msg assistant" id="thinking"><div class="bubble">${spinner(state.settings?.local_first ? "Thinking on this laptop (add a free Gemini key in Settings for faster answers)" : body.web ? "Reading your notes and searching the web" : "Reading your notes")}</div></div>`);
    msgs.scrollTop = msgs.scrollHeight;
    try {
      const r = await api(`/api/courses/${c.id}/chat`, body);
      list.push({ id: r.id, role: "assistant", text: r.text, sources: r.sources, created: Date.now() / 1000 });
      draw(list); showSources(r.sources);
    } catch (e) { $("#thinking")?.remove(); list.pop(); draw(list); q.value = body.text; fail(e); }
  }
  state.chatSend = send;
}

function msgHtml(m) {
  if (m.role === "user") return `<div class="msg user"><div class="bubble">${esc(m.text)}</div></div>`;
  const web = (m.sources || []).filter(s => s.kind === "web").length, course = (m.sources || []).filter(s => s.kind === "course" && s.cited).length;
  return `<div class="msg assistant" data-id="${m.id || ""}"><div class="bubble md">${md(m.text)}</div>
    <div class="actions"><button class="chip" data-act="simpler">Simpler</button><button class="chip" data-act="example">Example</button><button class="chip" data-act="steps">Steps</button>
    <button class="chip" data-act="card">Make card</button><button class="chip" data-act="copy">Copy</button><button class="chip" data-act="src">Sources${(m.sources || []).length ? ` (${m.sources.length})` : ""}</button></div>
    <div class="meta">${course ? "From your notes" : ""}${course && web ? " + " : ""}${web ? "web" : ""}</div></div>`;
}
function wireMsgs(root, list) {
  $$(".msg.assistant", root).forEach((el, idx) => {
    const m = list.filter(x => x.role === "assistant")[idx];
    $$(".chip", el).forEach(b => b.onclick = () => {
      const a = b.dataset.act;
      if (a === "copy") { navigator.clipboard.writeText(m.text); toast("Copied."); }
      else if (a === "src") showSources(m.sources);
      else if (a === "card") cardFromText(m.text);
      else state.chatSend && state.chatSend(a);
    });
    $$(".cite", el).forEach(ci => ci.onclick = () => openSource(m.sources, ci));
  });
}
function showSources(srcs) {
  const box = $("#sources"); if (!box) return;
  state.sources = srcs || [];
  if (!state.sources.length) { box.innerHTML = `<h3>Sources</h3><div class="muted small">No sources for this answer.</div>`; return; }
  const course = state.sources.filter(s => s.kind === "course"), web = state.sources.filter(s => s.kind === "web");
  box.innerHTML = `<h3>Sources</h3>${course.length ? `<div class="muted small" style="margin:8px 0">From your notes</div>` : ""}
    ${course.map(s => `<div class="src" data-f="${s.file_id}"><div class="t"><span class="cite">S${s.n}</span> ${esc(s.file)}${s.page ? `, ${esc(s.page)}` : ""}</div><div class="q">${esc(s.quote)}</div></div>`).join("")}
    ${web.length ? `<div class="muted small" style="margin:12px 0 8px">From the web</div>` : ""}
    ${web.map((s, i) => `<a class="src" style="display:block;text-decoration:none;color:inherit" href="${esc(s.url)}" target="_blank" rel="noopener"><div class="t"><span class="cite web">W${i + 1}</span> ${esc(s.title)}</div><div class="q">${esc(s.url)}</div></a>`).join("")}`;
  $$(".src[data-f]", box).forEach(el => el.onclick = () => previewFile(+el.dataset.f));
}
function openSource(srcs, el) {
  if (el.dataset.s) { const s = (srcs || []).find(x => x.kind === "course" && x.n === +el.dataset.s); if (s) previewFile(s.file_id, s.quote); }
  else { const web = (srcs || []).filter(x => x.kind === "web"); const s = web[+el.dataset.w - 1]; if (s) window.open(s.url, "_blank"); }
}

function cardFromText(text) {
  const m = modal(`<h2>Make a flashcard</h2><label class="field"><span>Front (question)</span><textarea id="fF" rows="2"></textarea></label>
    <label class="field"><span>Back (answer)</span><textarea id="fB" rows="5">${esc(text.replace(/\[(S|W)\d+\]/g, "").slice(0, 600))}</textarea></label>
    <div class="row" style="justify-content:space-between"><button class="btn ghost" id="fAI">Let AI make cards from this</button><button class="btn primary" id="fSave">Save card</button></div>`);
  $("#fF").focus();
  $("#fSave").onclick = async () => { try { await api(`/api/courses/${state.course.id}/cards`, { front: $("#fF").value, back: $("#fB").value, source: "chat" }); closeModal(); toast("Card saved. Review it in Flashcards."); refreshDue(); } catch (e) { fail(e); } };
  $("#fAI").onclick = async () => { $("#fAI").innerHTML = spinner("Making cards"); try { const r = await api(`/api/courses/${state.course.id}/cards/generate`, { text, count: 5 }); closeModal(); toast(`${plural(r.cards.length, "card")} added.`); refreshDue(); } catch (e) { fail(e); $("#fAI").textContent = "Let AI make cards from this"; } };
}
async function refreshDue() { await loadHome(); state.course = state.home.courses.find(c => c.id === state.course.id); const b = $(".tool[data-tool=cards]"); if (b) { $(".badge", b)?.remove(); if (state.course.due) b.insertAdjacentHTML("beforeend", `<span class="badge">${state.course.due}</span>`); } }

// ---------------------------------------------------------------- file preview
async function previewFile(fid, quote) {
  let files = state.files || [];
  let f = files.find(x => x.id === fid);
  if (!f) { files = (await api(`/api/courses/${state.course.id}/files`)).files; state.files = files; f = files.find(x => x.id === fid); }
  if (!f) return toast("That file was removed.", true);
  const raw = `/api/files/${fid}/raw?t=${encodeURIComponent(TOKEN)}`;
  let body;
  if (f.kind === "pdf") body = `<iframe class="preview" src="${raw}"></iframe>`;
  else if (f.kind === "image") body = `<img class="preview" src="${raw}" alt="">`;
  else body = `<div class="note-view card md" id="pvText">${spinner("Loading")}</div>`;
  modal(`<h2>${esc(f.name)}</h2>${quote ? `<blockquote class="muted small" style="border-left:3px solid var(--accent);padding-left:10px;margin:0 0 12px">${esc(quote)}…</blockquote>` : ""}${body}
    <div class="row" style="margin-top:12px;justify-content:flex-end"><a class="btn small" href="${raw}" target="_blank">Open original</a></div>`, true);
  if ($("#pvText")) { const t = await api(`/api/files/${fid}/text`); $("#pvText").innerHTML = `<div style="white-space:pre-wrap">${esc(t.text || "No text found.")}</div>`; }
}

// ---------------------------------------------------------------- materials
async function toolMaterials() {
  const c = state.course;
  $("#work").innerHTML = `<div class="page"><div class="page-narrow">
    <div class="toolbar"><div><h2 style="margin:0">Materials</h2><div class="muted small">Lecture notes, slides, past papers, photos. Soma reads them so every answer and quiz comes from your course.</div></div></div>
    <div class="drop" id="drop"><div class="up">↑</div><b>Drop files here</b> or click to choose<div class="small">PDF, Word, PowerPoint, text, photos · up to 300 MB each</div></div>
    <div class="row" style="margin-top:12px"><input type="text" id="folder" class="grow" placeholder="Folder for new files (optional), e.g. Week 3 or Past papers" list="folders"><datalist id="folders"></datalist>
      <button class="btn" id="addLink">Add a web link</button><button class="btn" id="addNote">Type a note</button></div>
    <div id="fileList">${spinner("Loading")}</div></div></div>`;
  const drop = $("#drop");
  drop.onclick = async () => upload(await pickFiles(".pdf,.docx,.pptx,.txt,.md,.csv,.html,.png,.jpg,.jpeg,.webp,.gif,.bmp,.heic"));
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); upload([...e.dataTransfer.files]); };
  $("#addLink").onclick = () => {
    modal(`<h2>Add a web page or online PDF</h2><label class="field"><span>Link</span><input type="url" id="lUrl" placeholder="https://…"></label><div class="row" style="justify-content:flex-end"><button class="btn primary" id="lGo">Add</button></div>`);
    $("#lUrl").focus();
    $("#lGo").onclick = async () => { $("#lGo").innerHTML = spinner("Reading"); try { await api(`/api/courses/${c.id}/link`, { url: $("#lUrl").value, folder: $("#folder").value }); closeModal(); toast("Page added."); loadFiles(); } catch (e) { fail(e); $("#lGo").textContent = "Add"; } };
  };
  $("#addNote").onclick = () => {
    modal(`<h2>Type or paste a note</h2><label class="field"><span>Title</span><input type="text" id="nT" placeholder="e.g. Lecture 4 notes"></label><label class="field"><span>Text</span><textarea id="nX" rows="12"></textarea></label><div class="row" style="justify-content:flex-end"><button class="btn primary" id="nGo">Save</button></div>`);
    $("#nGo").onclick = async () => { try { await api(`/api/courses/${c.id}/note`, { title: $("#nT").value, text: $("#nX").value, folder: $("#folder").value }); closeModal(); toast("Note saved."); loadFiles(); } catch (e) { fail(e); } };
  };
  async function upload(files) {
    if (!files.length) return;
    const folder = $("#folder").value.trim();
    for (const f of files) {
      toast(`Uploading ${f.name}…`, false, 2000);
      try { await api(`/api/courses/${c.id}/upload?name=${encodeURIComponent(f.name)}&folder=${encodeURIComponent(folder)}`, f); }
      catch (e) { fail(e); }
    }
    loadFiles();
  }
  let timer;
  async function loadFiles() {
    clearTimeout(timer);
    const box = $("#fileList"); if (!box) return;
    const { files } = await api(`/api/courses/${c.id}/files`);
    state.files = files;
    const folders = [...new Set(files.map(f => f.folder))].sort((a, b) => (a === "") - (b === "") || a.localeCompare(b));
    $("#folders").innerHTML = folders.filter(Boolean).map(f => `<option value="${esc(f)}">`).join("");
    if (!files.length) { box.innerHTML = `<div class="empty">No materials yet. Drop your lecture notes, slides or past papers above.</div>`; return; }
    const label = { pdf: "PDF", word: "DOC", slides: "PPT", image: "IMG", text: "TXT", other: "FILE" };
    const st = f => f.status === "reading" ? `<span class="status reading">Reading…</span>` : f.status === "ready" ? `<span class="status ready">Ready${f.note ? " · " + esc(f.note) : ""}</span>` : `<span class="status ${f.status}">${esc(f.note || f.status)}</span>`;
    box.innerHTML = folders.map(fo => `<div class="folder"><h3>${esc(fo || "Unsorted")}</h3>${files.filter(f => f.folder === fo).map(f => `
      <div class="file" data-id="${f.id}"><div class="ic ${f.kind}">${label[f.kind] || "FILE"}</div>
      <div class="info"><div class="name" title="${esc(f.name)}">${esc(f.name)}</div><div class="small muted">${f.pages && (f.kind === "pdf" || f.kind === "slides") ? plural(f.pages, f.kind === "slides" ? "slide" : "page") + " · " : ""}${f.size >= 1048576 ? (f.size / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(f.size / 1024)) + " KB"} · ${f.source_url ? "from the web · " : ""}${st(f)}</div></div>
      <div class="acts"><button class="btn small ghost" data-a="view">View</button><button class="btn small ghost" data-a="sum">Summarise</button><button class="btn small ghost" data-a="quiz">Quiz me</button><button class="btn small ghost" data-a="cards">Cards</button><button class="btn small ghost" data-a="more">⋯</button></div></div>`).join("")}</div>`).join("");
    $$(".file", box).forEach(el => {
      const f = files.find(x => x.id === +el.dataset.id);
      $$("button", el).forEach(b => b.onclick = async () => {
        const a = b.dataset.a;
        if (a === "view") previewFile(f.id);
        if (a === "sum") { state.tool = "notes"; state.prefill = { file_ids: [f.id] }; renderCourse(); }
        if (a === "quiz") { state.tool = "quiz"; state.prefill = { file_ids: [f.id] }; renderCourse(); }
        if (a === "cards") { b.innerHTML = spinner(""); try { const r = await api(`/api/courses/${c.id}/cards/generate`, { file_ids: [f.id], count: 15 }); toast(`${plural(r.cards.length, "flashcard")} made from ${f.name}.`); refreshDue(); } catch (e) { fail(e); } b.textContent = "Cards"; }
        if (a === "more") {
          modal(`<h2>${esc(f.name)}</h2><label class="field"><span>Folder</span><input type="text" id="mvF" value="${esc(f.folder)}" list="folders2"><datalist id="folders2">${folders.filter(Boolean).map(x => `<option value="${esc(x)}">`).join("")}</datalist></label>
            <div class="row" style="justify-content:space-between"><div class="row"><button class="btn danger ghost" id="fDel">Delete file</button><button class="btn ghost" id="fRe">Read again</button></div><button class="btn primary" id="fSave">Save</button></div>`);
          $("#fSave").onclick = async () => { await api(`/api/files/${f.id}/update`, { folder: $("#mvF").value }); closeModal(); loadFiles(); };
          $("#fRe").onclick = async () => { await api(`/api/files/${f.id}/reread`, {}); closeModal(); loadFiles(); };
          $("#fDel").onclick = async () => { await api(`/api/files/${f.id}/delete`, {}); closeModal(); toast("File deleted."); loadFiles(); };
        }
      });
    });
    if (files.some(f => f.status === "reading")) timer = setTimeout(loadFiles, 2500);
  }
  loadFiles();
}

// ---------------------------------------------------------------- quiz
async function fileChecks(cid, selected = []) {
  const { files } = await api(`/api/courses/${cid}/files`);
  state.files = files;
  const ok = files.filter(f => f.status === "ready");
  if (!ok.length) return `<div class="muted small">No materials ready yet. Add some in Materials first.</div>`;
  return `<div class="checks">${ok.map(f => `<label class="chip ${selected.includes(f.id) ? "on" : ""}"><input type="checkbox" value="${f.id}" ${selected.includes(f.id) ? "checked" : ""} hidden>${esc(f.name.length > 40 ? f.name.slice(0, 38) + "…" : f.name)}</label>`).join("")}</div>`;
}
function wireChecks(root) { $$(".checks label", root).forEach(l => l.onclick = e => { e.preventDefault(); const i = $("input", l); i.checked = !i.checked; l.classList.toggle("on", i.checked); }); }
const checked = root => $$(".checks input:checked", root).map(i => +i.value);

async function toolQuiz() {
  const c = state.course;
  const pre = state.prefill || {}; state.prefill = null;
  $("#work").innerHTML = `<div class="page"><div class="page-narrow stack" id="qz">
    <div><h2 style="margin:0">Make a quiz</h2><div class="muted small">Questions come only from your ${esc(c.name)} materials. Name a topic to focus on, or leave it blank for the whole course.</div></div>
    <div class="card stack">
      <label class="field"><span>Topic or area (optional)</span><input type="text" id="qTopic" placeholder="e.g. hypothesis testing, chapter 4, week 6 lecture"></label>
      <div><div class="muted small" style="margin-bottom:6px">Only from these files (optional)</div><div id="qFiles">${spinner("Loading")}</div></div>
      <div class="row">
        <div><div class="muted small" style="margin-bottom:6px">Question types</div><div class="checks" id="qTypes">
          <label class="chip on"><input type="checkbox" value="mcq" checked hidden>Multiple choice</label><label class="chip"><input type="checkbox" value="tf" hidden>True / false</label><label class="chip"><input type="checkbox" value="short" hidden>Short answer</label></div></div>
        <label class="field" style="width:110px;margin:0"><span>Questions</span><input type="number" id="qCount" value="10" min="1" max="40"></label>
        <label class="field" style="width:150px;margin:0"><span>Difficulty</span><select id="qDiff"><option>easy</option><option selected>medium</option><option>hard</option><option value="exam-level">exam level</option></select></label>
      </div>
      <div class="row" style="justify-content:flex-end"><button class="btn primary" id="qGo">Start quiz</button></div>
    </div>
    <div id="qPast"></div></div></div>`;
  $("#qFiles").innerHTML = await fileChecks(c.id, pre.file_ids || []);
  wireChecks($("#qFiles")); wireChecks($("#qTypes"));
  $("#qGo").onclick = async () => {
    const types = $$("#qTypes input:checked").map(i => i.value);
    $("#qGo").disabled = true; $("#qGo").innerHTML = spinner(state.settings?.local_first ? "Writing questions on this laptop, this can take a few minutes" : "Writing your questions");
    try { const quiz = await api(`/api/courses/${c.id}/quiz`, { topic: $("#qTopic").value, count: +$("#qCount").value, types, difficulty: $("#qDiff").value, file_ids: checked($("#qFiles")) }); runQuiz(quiz); }
    catch (e) { fail(e); $("#qGo").disabled = false; $("#qGo").textContent = "Start quiz"; }
  };
  const { quizzes } = await api(`/api/courses/${c.id}/quizzes`);
  const done = quizzes.filter(q => q.finished);
  if (done.length) $("#qPast").innerHTML = `<h3>Past quizzes</h3>${done.slice(0, 10).map(q => `<div class="file" data-id="${q.id}" style="cursor:pointer"><div class="info"><div class="name">${esc(q.topic || "Whole course")}</div><div class="small muted">${when(q.finished)}</div></div><b>${q.score}/${q.total}</b></div>`).join("")}`;
  $$("#qPast .file").forEach(el => el.onclick = async () => { const q = await api(`/api/quizzes/${el.dataset.id}`); showResults(q.id, { score: q.score, total: q.total, results: q.review.map((r, i) => ({ ...r, i })) }, true); });
}

function runQuiz(quiz) {
  const answers = {};
  let i = 0;
  const qs = quiz.questions;
  const draw = () => {
    const q = qs[i];
    $("#work").innerHTML = `<div class="page"><div class="qcard">
      <div class="row" style="justify-content:space-between"><div class="muted small">${esc(quiz.topic || state.course.name)} · Question ${i + 1} of ${qs.length}</div><button class="btn small ghost" id="qQuit">Stop</button></div>
      <div class="progressbar"><div style="width:${100 * i / qs.length}%"></div></div>
      <h2 class="qtext">${md(q.question).replace(/^<p>|<\/p>$/g, "")}</h2>
      <div style="margin-top:16px">${q.type === "short" ? `<textarea id="qa" rows="4" placeholder="Type your answer">${esc(answers[i] || "")}</textarea>` :
        q.options.map((o, k) => `<button class="opt ${answers[i] === o ? "sel" : ""}" data-o="${k}"><span class="k">${"ABCDEFGH"[k]}</span><span>${esc(o)}</span></button>`).join("")}</div>
      <div class="row" style="justify-content:space-between;margin-top:18px"><button class="btn ghost" id="qPrev" ${i ? "" : "disabled"}>Back</button>
        <button class="btn primary" id="qNext">${i === qs.length - 1 ? "Finish and mark" : "Next"}</button></div>
      <div class="muted small" style="margin-top:12px">Keys: 1–4 to pick, Enter for next.</div></div></div>`;
    $$(".opt").forEach(b => b.onclick = () => { answers[i] = q.options[+b.dataset.o]; $$(".opt").forEach(x => x.classList.remove("sel")); b.classList.add("sel"); });
    $("#qPrev").onclick = () => { save(); i--; draw(); };
    $("#qNext").onclick = next;
    $("#qQuit").onclick = () => toolQuiz();
    $("#qa")?.focus();
  };
  const save = () => { if ($("#qa")) answers[i] = $("#qa").value; };
  const next = async () => {
    save();
    if (i < qs.length - 1) { i++; return draw(); }
    $("#qNext").disabled = true; $("#qNext").innerHTML = spinner("Marking");
    try { const r = await api(`/api/quizzes/${quiz.id}/grade`, { answers }); document.onkeydown = null; showResults(quiz.id, r); refreshDue(); }
    catch (e) { fail(e); $("#qNext").disabled = false; $("#qNext").textContent = "Finish and mark"; }
  };
  document.onkeydown = e => {
    if (!$(".qcard") || e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT") return;
    const k = +e.key; if (k >= 1 && k <= 8) $$(".opt")[k - 1]?.click();
    if (e.key === "Enter") next();
  };
  draw();
}

function showResults(quizId, r, past = false) {
  const pct = Math.round(100 * r.score / Math.max(1, r.total));
  const verdict = pct >= 85 ? "Excellent work!" : pct >= 65 ? "Good, a few to go over." : pct >= 40 ? "Getting there. Review the ones below." : "Worth another look at this topic.";
  $("#work").innerHTML = `<div class="page"><div class="qcard stack">
    <div class="card" style="text-align:center"><div class="score">${r.score}/${r.total}</div><div>${past ? "Past quiz" : verdict}</div>
      <div class="row" style="justify-content:center;margin-top:12px">${!past && r.score < r.total ? `<button class="btn primary" id="qRetry">Retry the ones I missed</button>` : ""}<button class="btn" id="qNew">New quiz</button></div></div>
    ${r.results.map(x => {
      const ok = x.correct === true, no = x.correct === false;
      return `<div class="card result ${ok ? "ok" : no ? "no" : ""}"><div class="muted small">${esc(x.topic)}${x.where ? " · " + esc(x.where) : ""}</div>
      <div style="font-weight:600;margin:4px 0 8px">${x.i + 1}. ${esc(x.question)}</div>
      ${x.given !== undefined && x.given !== "" ? `<div>Your answer: <b style="color:${ok ? "var(--good)" : no ? "var(--bad)" : "inherit"}">${esc(x.given)}</b></div>` : `<div class="muted">No answer given</div>`}
      ${!ok ? `<div>Correct answer: <b>${esc(x.answer)}</b></div>` : ""}
      ${x.feedback ? `<div class="small" style="margin-top:6px">${esc(x.feedback)}</div>` : ""}
      ${x.explanation ? `<div class="muted small" style="margin-top:6px">${esc(x.explanation)}</div>` : ""}</div>`;
    }).join("")}</div></div>`;
  $("#qNew").onclick = () => toolQuiz();
  if ($("#qRetry")) $("#qRetry").onclick = async () => { try { runQuiz(await api(`/api/quizzes/${quizId}/retry`, {})); } catch (e) { fail(e); } };
}

// ---------------------------------------------------------------- flashcards
async function toolCards() {
  const c = state.course;
  $("#work").innerHTML = `<div class="page"><div class="page-narrow stack" id="cardsPage">${spinner("Loading")}</div></div>`;
  const data = await api(`/api/courses/${c.id}/cards`);
  let due = data.due, idx = 0, flipped = false;
  const page = $("#cardsPage");
  const drawReview = () => {
    if (idx >= due.length) {
      page.innerHTML = `<div class="toolbar"><h2 style="margin:0">Flashcards</h2><div class="row"><button class="btn" id="cAdd">Add a card</button><button class="btn primary" id="cGen">Make cards with AI</button></div></div>
        <div class="card empty"><div class="big">${data.all.length ? "🎉" : "🗂"}</div>${data.all.length ? `All caught up! ${plural(data.all.length, "card")} in this course. Soma will bring them back when they're due.` : "No cards yet. Let AI make them from your materials, or add your own."}</div>
        ${data.all.length ? `<div><h3>All cards</h3>${data.all.map(cd => `<div class="file"><div class="info"><div class="name">${esc(cd.front)}</div><div class="small muted">${esc(cd.back.slice(0, 120))}</div></div><div class="small muted">${cd.due <= Date.now() / 1000 ? "due now" : "due " + new Date(cd.due * 1000).toLocaleDateString()}</div><button class="btn small ghost" data-del="${cd.id}">Delete</button></div>`).join("")}</div>` : ""}`;
      wireTop();
      $$("[data-del]", page).forEach(b => b.onclick = async () => { await api(`/api/cards/${b.dataset.del}/delete`, {}); toolCards(); refreshDue(); });
      return;
    }
    const cd = due[idx]; flipped = false;
    page.innerHTML = `<div class="toolbar"><div><h2 style="margin:0">Flashcards</h2><div class="muted small">${due.length - idx} left today · Space to flip, 1–4 to grade</div></div><div class="row"><button class="btn" id="cAdd">Add a card</button><button class="btn" id="cGen">Make cards with AI</button></div></div>
      <div class="flash-wrap"><div class="flash" id="flash"><div class="face front"><div>${md(cd.front)}</div><div class="hint">Click or press Space to see the answer</div></div><div class="face back"><div class="md">${md(cd.back)}</div></div></div></div>
      <div class="grades" id="grades" style="visibility:hidden">
        <button class="btn" data-g="0">Again<small>10 min</small></button><button class="btn" data-g="1">Hard<small>${cd.reps ? "a bit later" : "1 day"}</small></button>
        <button class="btn primary" data-g="2">Good<small>${cd.reps ? Math.round(cd.interval * cd.ease) + " days" : "1 day"}</small></button><button class="btn" data-g="3">Easy<small>${cd.reps ? Math.round(cd.interval * cd.ease * 1.3) + " days" : "3 days"}</small></button></div>`;
    const flip = () => { flipped = !flipped; $("#flash").classList.toggle("flipped", flipped); $("#grades").style.visibility = "visible"; };
    $("#flash").onclick = flip;
    $$("#grades .btn").forEach(b => b.onclick = () => grade(+b.dataset.g));
    document.onkeydown = e => { if (!$("#flash") || e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return; if (e.code === "Space") { e.preventDefault(); flip(); } if (flipped && "1234".includes(e.key)) grade(+e.key - 1); };
    wireTop();
  };
  const grade = async g => { const cd = due[idx]; try { await api(`/api/cards/${cd.id}/review`, { grade: g }); } catch (e) { return fail(e); } if (g === 0) due.push(cd); idx++; drawReview(); if (idx >= due.length) refreshDue(); };
  const wireTop = () => {
    $("#cAdd").onclick = () => cardFromText("");
    $("#cGen").onclick = async () => {
      modal(`<h2>Make flashcards with AI</h2><label class="field"><span>Topic (optional)</span><input type="text" id="gT" placeholder="e.g. key definitions in chapter 2"></label>
        <div class="muted small" style="margin-bottom:6px">From these files (optional)</div><div id="gF">${spinner("")}</div>
        <div class="row" style="justify-content:space-between;margin-top:14px"><label class="field" style="width:120px;margin:0"><span>How many</span><input type="number" id="gN" value="15" min="1" max="50"></label><button class="btn primary" id="gGo">Make cards</button></div>`);
      $("#gF").innerHTML = await fileChecks(c.id); wireChecks($("#gF"));
      $("#gGo").onclick = async () => { $("#gGo").innerHTML = spinner("Making cards"); try { const r = await api(`/api/courses/${c.id}/cards/generate`, { topic: $("#gT").value, count: +$("#gN").value, file_ids: checked($("#gF")) }); closeModal(); toast(`${plural(r.cards.length, "card")} added.`); refreshDue(); toolCards(); } catch (e) { fail(e); $("#gGo").textContent = "Make cards"; } };
    };
  };
  drawReview();
}

// ---------------------------------------------------------------- answer a question
async function toolAnswer() {
  const c = state.course;
  state.pendingImages = [];
  const v = state.settings?.voice || "simple";
  $("#work").innerHTML = `<div class="chat"><div class="chat-main"><div class="msgs"><div class="msg" style="max-width:800px">
    <h2 style="margin:0">Answer a question</h2><div class="muted small" style="margin-bottom:14px">Paste an exam or assignment question, or add a photo of it. Soma answers from your ${esc(c.name)} notes first, then the web, and rewrites the answer in natural wording.</div>
    <div class="card"><textarea id="aq" rows="5" placeholder="Paste the question here (Ctrl+V also pastes a photo)"></textarea><div class="thumbs" id="athumbs" style="margin-top:8px"></div>
      <div class="row" style="justify-content:space-between;margin-top:10px"><div class="row"><button class="chip" id="aAttach">📎 Photo of question</button>
        <div class="checks" id="aSrc"><label class="chip on" data-v="web">Course + web</label><label class="chip" data-v="course">Course only</label></div>
        <select id="aVoice" style="width:auto"><option value="simple">Simple wording</option><option value="exam">Exam style</option><option value="casual">Casual</option></select></div>
        <button class="btn primary" id="aGo">Answer</button></div></div>
    <div id="aOut" style="margin-top:16px"></div></div></div></div>
    <aside class="sources" id="sources"><h3>Sources</h3><div class="muted small">Notes and web pages used for the answer appear here.</div></aside></div>`;
  $("#aVoice").value = v;
  const examOpt = examControls($("#aVoice"), "answer");
  const add = imageInput($("#athumbs"));
  $("#aAttach").onclick = async () => add(await pickFiles("image/*"));
  $("#aq").addEventListener("paste", e => { const f = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith("image/")); if (f.length) { e.preventDefault(); add(f); } });
  let web = true;
  $$("#aSrc label").forEach(l => l.onclick = () => { $$("#aSrc label").forEach(x => x.classList.remove("on")); l.classList.add("on"); web = l.dataset.v === "web"; });
  $("#aGo").onclick = async () => {
    const question = $("#aq").value.trim();
    if (!question && !state.pendingImages.length) return toast("Paste a question or add a photo of it.", true);
    $("#aGo").disabled = true;
    $("#aOut").innerHTML = `<div class="card">${spinner(web ? "Checking your notes and the web" : "Checking your notes")}</div>`;
    try {
      const r = await api(`/api/courses/${c.id}/answer`, { question, web, images: state.pendingImages, voice: $("#aVoice").value, exam: examOpt.exam(), marks: examOpt.marks() });
      $("#aOut").innerHTML = `<div class="card"><div class="row" style="margin-bottom:10px">${r.from_course ? `<span class="chip on">From your notes</span>` : ""}${r.from_web ? `<span class="chip on">From the web</span>` : ""}${!r.from_course && !r.from_web ? `<span class="chip">General knowledge</span>` : ""}</div>
        <div class="md" id="aText">${md(r.text)}</div>
        <div class="actions row" style="margin-top:12px"><button class="chip" id="aCopy">Copy</button><button class="chip" id="aOrig">Show original wording</button><button class="chip" id="aCard">Make card</button></div></div>`;
      showSources(r.sources);
      $$("#aText .cite").forEach(ci => ci.onclick = () => openSource(r.sources, ci));
      $("#aCopy").onclick = () => { navigator.clipboard.writeText(r.text.replace(/\s*\[(S|W)\d+\]/g, "")); toast("Copied (without the source tags)."); };
      let orig = false;
      $("#aOrig").onclick = () => { orig = !orig; $("#aText").innerHTML = md(orig ? r.original : r.text); $("#aOrig").textContent = orig ? "Show natural wording" : "Show original wording"; };
      $("#aCard").onclick = () => cardFromText(r.text);
    } catch (e) { $("#aOut").innerHTML = ""; fail(e); }
    $("#aGo").disabled = false;
  };
}

// ---------------------------------------------------------------- summaries
async function toolNotes() {
  const c = state.course;
  const pre = state.prefill || {}; state.prefill = null;
  $("#work").innerHTML = `<div class="page"><div class="page-narrow stack">
    <div><h2 style="margin:0">Summaries and revision sheets</h2><div class="muted small">Turn your materials into notes you can revise from.</div></div>
    <div class="card stack"><div class="checks" id="nKind"><label class="chip on" data-k="summary">Summary</label><label class="chip" data-k="cheatsheet">Cheat sheet</label><label class="chip" data-k="keyterms">Key terms</label><label class="chip" data-k="questions">Likely exam questions</label></div>
      <label class="field"><span>Topic (optional)</span><input type="text" id="nTopic" placeholder="Leave blank for the whole course or the files you pick"></label>
      <div><div class="muted small" style="margin-bottom:6px">From these files (optional)</div><div id="nFiles">${spinner("")}</div></div>
      <div class="row" style="justify-content:flex-end"><button class="btn primary" id="nGo">Write it</button></div></div>
    <div id="nList"></div></div></div>`;
  $("#nFiles").innerHTML = await fileChecks(c.id, pre.file_ids || []); wireChecks($("#nFiles"));
  let kind = "summary";
  $$("#nKind label").forEach(l => l.onclick = () => { $$("#nKind label").forEach(x => x.classList.remove("on")); l.classList.add("on"); kind = l.dataset.k; });
  $("#nGo").onclick = async () => {
    $("#nGo").disabled = true; $("#nGo").innerHTML = spinner("Writing");
    try { const n = await api(`/api/courses/${c.id}/notes`, { kind, topic: $("#nTopic").value, file_ids: checked($("#nFiles")) }); showNote(n); list(); }
    catch (e) { fail(e); }
    $("#nGo").disabled = false; $("#nGo").textContent = "Write it";
  };
  async function list() {
    const { notes } = await api(`/api/courses/${c.id}/notes`);
    $("#nList").innerHTML = notes.length ? `<h3>Saved</h3>` + notes.map(n => `<div class="file" data-id="${n.id}" style="cursor:pointer"><div class="info"><div class="name">${esc(n.title)}</div><div class="small muted">${when(n.created)}</div></div><button class="btn small ghost" data-del="${n.id}">Delete</button></div>`).join("") : "";
    $$("#nList .file").forEach(el => el.onclick = e => { if (e.target.dataset.del) return; showNote(notes.find(n => n.id === +el.dataset.id)); });
    $$("#nList [data-del]").forEach(b => b.onclick = async () => { await api(`/api/notes/${b.dataset.del}/delete`, {}); list(); });
  }
  function showNote(n) {
    modal(`<h2>${esc(n.title)}</h2><div class="note-view md">${md(n.text)}</div><div class="row" style="justify-content:flex-end;margin-top:12px"><button class="btn" id="nCards">Make flashcards from this</button><button class="btn" id="nPrint">Print</button><button class="btn primary" id="nCopy">Copy</button></div>`, true);
    $("#nCopy").onclick = () => { navigator.clipboard.writeText(n.text); toast("Copied."); };
    $("#nCards").onclick = async () => { $("#nCards").innerHTML = spinner("Making cards"); try { const r = await api(`/api/courses/${c.id}/cards/generate`, { text: n.text, count: 15 }); toast(`${plural(r.cards.length, "card")} added.`); refreshDue(); } catch (e) { fail(e); } $("#nCards").textContent = "Make flashcards from this"; };
    $("#nPrint").onclick = () => { const w = window.open("", "_blank"); w.document.write(`<html><head><title>${esc(n.title)}</title><style>body{font:15px/1.6 Segoe UI,sans-serif;max-width:760px;margin:30px auto;color:#111}code{background:#eee}</style></head><body><h1>${esc(n.title)}</h1>${md(n.text)}</body></html>`); w.document.close(); w.print(); };
  }
  list();
}

// ---------------------------------------------------------------- progress
async function toolProgress() {
  const c = state.course;
  $("#work").innerHTML = `<div class="page"><div class="page-narrow">${spinner("Loading")}</div></div>`;
  const p = await api(`/api/courses/${c.id}/progress`);
  const avg = p.quizzes.length ? Math.round(100 * p.quizzes.reduce((a, q) => a + q.score / Math.max(1, q.total), 0) / p.quizzes.length) : null;
  const color = pct => pct >= 75 ? "var(--good)" : pct >= 50 ? "var(--warn)" : "var(--bad)";
  $("#work .page-narrow").innerHTML = `<div class="stack">
    <div class="toolbar"><h2 style="margin:0">Progress</h2>${p.exam ? `<div class="chip on">${p.exam.days < 0 ? "Exam was " + p.exam.date : p.exam.days === 0 ? "Exam is today!" : `${p.exam.days} days to the exam (${p.exam.date})`}</div>` : `<button class="btn small" id="setExam">Set exam date</button>`}</div>
    <div class="tiles">
      <div class="card tile"><div class="n">${p.streak}</div><div class="muted small">day study streak</div></div>
      <div class="card tile"><div class="n">${p.minutes_week}</div><div class="muted small">minutes studied this week</div></div>
      <div class="card tile"><div class="n">${avg === null ? "–" : avg + "%"}</div><div class="muted small">average quiz score</div></div>
      <div class="card tile"><div class="n">${p.cards.known || 0}/${p.cards.n || 0}</div><div class="muted small">flashcards learned</div></div>
    </div>
    ${p.weak.length ? `<div class="card"><h3>Focus on these</h3><div class="muted small" style="margin-bottom:10px">Your weakest topics so far.</div>${p.weak.map(t => `<div class="row" style="justify-content:space-between;padding:6px 0"><span>${esc(t.topic)} <span class="muted small">${t.pct}%</span></span><span class="row"><button class="btn small" data-quiz="${esc(t.topic)}">Quiz me</button><button class="btn small ghost" data-ask="${esc(t.topic)}">Explain it</button></span></div>`).join("")}</div>` : ""}
    <div class="card"><h3>Score by topic</h3>${p.topics.length ? p.topics.map(t => `<div class="tbar"><span title="${esc(t.topic)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(t.topic)}</span><div class="b"><div style="width:${t.pct}%;background:${color(t.pct)}"></div></div><span class="small">${t.pct}%</span></div>`).join("") : `<div class="muted">Take a quiz or review flashcards to see how you're doing per topic.</div>`}</div>
    ${p.quizzes.length > 1 ? `<div class="card"><h3>Quiz scores over time</h3><div class="spark">${p.quizzes.slice(-20).map(q => `<div title="${esc(q.topic || "Quiz")}: ${q.score}/${q.total}" style="height:${Math.max(4, 100 * q.score / Math.max(1, q.total))}%"></div>`).join("")}</div></div>` : ""}
  </div>`;
  $("#setExam")?.addEventListener("click", editCourse);
  $$("[data-quiz]").forEach(b => b.onclick = () => { state.tool = "quiz"; renderCourse(); setTimeout(() => { $("#qTopic") && ($("#qTopic").value = b.dataset.quiz); }, 300); });
  $$("[data-ask]").forEach(b => b.onclick = () => { state.tool = "chat"; renderCourse(); setTimeout(() => { if ($("#q")) { $("#q").value = `Explain ${b.dataset.ask} simply, with an example`; state.chatSend(); } }, 400); });
}

// ---------------------------------------------------------------- settings
async function renderSettings() {
  const { settings: s, home, version } = await api("/api/settings");
  state.settings = s;
  $("#main").innerHTML = `<div class="page"><div class="page-narrow">
    <h1>Settings</h1><div class="muted" style="margin-bottom:22px">Everything stays on this laptop, in <code>${esc(home)}</code>.</div>
    <div class="card set-section"><h2>AI brain (free)</h2>
      <div class="set-row"><div class="lbl"><b>Google Gemini key</b><small>Free, no card. Get one at <a href="https://aistudio.google.com/apikey" target="_blank">aistudio.google.com/apikey</a> → Create API key, then paste it here. Reads PDFs and photos and searches the web.</small></div></div>
      <div class="row"><input type="password" id="gKey" class="grow" placeholder="${s.gemini_key_set ? "Saved " + esc(s.gemini_key) + " (paste a new one to replace it)" : "Paste your Gemini key"}"><button class="btn" id="gTest">Test</button><button class="btn primary" id="gSave">Save</button></div>
      <div id="gMsg" class="small" style="margin-top:8px"></div>
      <div class="set-row" style="margin-top:8px"><div class="lbl"><b>Ollama (offline backup)</b><small id="oStatus">Checking…</small></div></div>
      <div class="set-row"><div class="lbl"><b>Offline only</b><small>Use only Ollama on this laptop. Nothing leaves your computer, but answers are slower and there's no web search.</small></div><label class="switch"><input type="checkbox" id="sOffline" ${s.offline_only ? "checked" : ""}><span class="track"></span></label></div>
      <details style="margin-top:8px" ${s.groq_key_set ? "" : "open"}><summary class="muted small" style="cursor:pointer">Fastest answers: Groq key (free)</summary><div class="muted small" style="margin-top:6px">Groq writes answers in seconds. Get a free key at <a href="https://console.groq.com/keys" target="_blank" rel="noopener">console.groq.com/keys</a>, then paste it here.</div><div class="row" style="margin-top:8px"><input type="password" id="gqKey" class="grow" placeholder="${s.groq_key_set ? "Saved " + esc(s.groq_key) : "Groq key"}"><button class="btn" id="gqSave">Save</button></div></details>
      <details style="margin-top:8px"><summary class="muted small" style="cursor:pointer">Optional: OpenRouter key</summary><div class="row" style="margin-top:8px"><input type="password" id="orKey" class="grow" placeholder="${s.openrouter_key_set ? "Saved " + esc(s.openrouter_key) : "OpenRouter key (has free models)"}"><button class="btn" id="orSave">Save</button></div></details>
    </div>
    <div class="card set-section"><h2>Answers</h2>
      <div class="set-row"><div class="lbl"><b>Natural-voice rewrite</b><small>After answering, Soma rewrites the answer so it reads naturally, keeping every fact and source.</small></div><label class="switch"><input type="checkbox" id="sHuman" ${s.humanize ? "checked" : ""}><span class="track"></span></label></div>
      <div class="set-row"><div class="lbl"><b>Voice</b><small>How rewritten answers sound.</small></div><select id="sVoice" style="width:auto"><option value="simple">Simple and friendly</option><option value="exam">Exam style</option><option value="casual">Casual</option></select></div>
      <div class="set-row"><div class="lbl"><b>Search the web by default in Chat</b></div><label class="switch"><input type="checkbox" id="sWeb" ${s.web_default ? "checked" : ""}><span class="track"></span></label></div>
      <div class="set-row"><div class="lbl"><b>Your first name</b><small>For the greeting on Home.</small></div><input type="text" id="sName" value="${esc(s.name)}" style="width:200px"></div>
    </div>
    <div class="card set-section"><h2>Desktop</h2>
      <div class="set-row"><div class="lbl"><b>Floating bubble</b><small>The round Soma icon that floats on your screen. Click it to open Soma.</small></div><label class="switch"><input type="checkbox" id="sBubble" ${s.bubble ? "checked" : ""}><span class="track"></span></label></div>
      <div class="set-row"><div class="lbl"><b>Bubble fades when the mouse is still</b></div><label class="switch"><input type="checkbox" id="sFade" ${s.bubble_fade ? "checked" : ""}><span class="track"></span></label></div>
      <div class="set-row"><div class="lbl"><b>Open Soma shortcut</b><small>Works from any app, even with the bubble off.</small></div><input type="text" id="sKeyOpen" value="${esc(s.hotkey_open)}" style="width:170px"></div>
      <div class="set-row"><div class="lbl"><b>Quick ask shortcut</b><small>A small ask box over whatever you're doing.</small></div><input type="text" id="sKeyQuick" value="${esc(s.hotkey_quick)}" style="width:170px"></div>
      <div class="set-row" id="startupRow" hidden><div class="lbl"><b>Start with Windows</b><small>Soma's bubble and shortcuts are ready as soon as you sign in.</small></div><label class="switch"><input type="checkbox" id="sStartup"><span class="track"></span></label></div>
      <div class="set-row"><div class="lbl"><b>Light mode</b></div><label class="switch"><input type="checkbox" id="sTheme" ${s.theme === "light" ? "checked" : ""}><span class="track"></span></label></div>
    </div>
    <div class="card set-section"><h2>About</h2><div class="set-row"><div class="lbl">Soma ${esc(version)} · free and local</div><button class="btn danger" id="sQuit">Quit Soma</button></div></div>
  </div></div>`;
  $("#sVoice").value = s.voice;
  const save = async ch => { try { state.settings = (await api("/api/settings", ch)).settings; toast("Saved."); } catch (e) { fail(e); } };
  $("#gTest").onclick = async () => { $("#gMsg").innerHTML = spinner("Testing"); try { const r = await api("/api/test-gemini", { key: $("#gKey").value }); $("#gMsg").innerHTML = `<span class="ok-dot"></span>Works! Soma will use <b>${esc(r.model)}</b>.`; } catch (e) { $("#gMsg").innerHTML = `<span class="ok-dot off"></span>${esc(e.message)}`; } };
  $("#gSave").onclick = async () => { const k = $("#gKey").value.trim(); if (!k) return toast("Paste the key first.", true); await save({ gemini_key: k }); $("#gTest").click(); $("#gKey").value = ""; };
  $("#orSave").onclick = () => save({ openrouter_key: $("#orKey").value.trim() });
  $("#gqSave").onclick = () => save({ groq_key: $("#gqKey").value.trim() });
  $("#sOffline").onchange = e => save({ offline_only: e.target.checked });
  $("#sHuman").onchange = e => save({ humanize: e.target.checked });
  $("#sVoice").onchange = e => save({ voice: e.target.value });
  $("#sWeb").onchange = e => save({ web_default: e.target.checked });
  $("#sName").onchange = e => save({ name: e.target.value.trim() });
  $("#sBubble").onchange = e => save({ bubble: e.target.checked });
  $("#sFade").onchange = e => save({ bubble_fade: e.target.checked });
  $("#sKeyOpen").onchange = e => save({ hotkey_open: e.target.value.trim() });
  $("#sKeyQuick").onchange = e => save({ hotkey_quick: e.target.value.trim() });
  $("#sTheme").onchange = e => { const t = e.target.checked ? "light" : "dark"; document.documentElement.dataset.theme = t; save({ theme: t }); };
  $("#sQuit").onclick = async () => { await api("/api/quit", {}); document.body.innerHTML = `<div class="empty" style="padding-top:20vh">Soma has closed. You can close this window.</div>`; window.close(); };
  api("/api/desktop").then(d => { if (d.windows) { $("#startupRow").hidden = false; $("#sStartup").checked = d.startup; $("#sStartup").onchange = async e => { try { await api("/api/desktop", { startup: e.target.checked }); toast("Saved."); } catch (err) { fail(err); } }; } }).catch(() => { });
  try {
    const st = await api("/api/status");
    const o = st.ollama;
    $("#oStatus").innerHTML = o.running ? `<span class="ok-dot"></span>Running with ${plural(o.models.length, "model")}${o.vision.length ? ` (${esc(o.vision[0])} can read photos)` : ". Add one that can read photos: <code>ollama pull gemma3:4b</code>"}.`
      : `<span class="ok-dot off"></span>Not running. Optional: install it free from <a href="https://ollama.com/download" target="_blank">ollama.com</a>, then in a terminal run <code>ollama pull gemma3:4b</code> (about 3 GB).`;
  } catch (e) { $("#oStatus").textContent = "Couldn't check."; }
}

// ---------------------------------------------------------------- quick ask window
// "Exam answer" switch + marks picker, placed right after `anchor`; remembers its setting per place (key).
function examControls(anchor, key) {
  const el = (tag, props = {}, kids = []) => { const n = Object.assign(document.createElement(tag), props); kids.forEach(k => n.append(k)); return n; };
  const box = el("input", { type: "checkbox", checked: localStorage.getItem(`soma-${key}-exam`) === "1" });
  const sw = el("label", { className: "switch small", title: "Lay the answer out like a model exam answer" },
    [box, el("span", { className: "track" }), "Exam answer"]);
  const marks = el("select", { title: "How many marks the question is worth" });
  marks.style.width = "auto";
  [["0", "Any marks"], ...[2, 5, 10, 15, 20, 25].map(n => [String(n), `${n} marks`])]
    .forEach(([v, t]) => marks.append(el("option", { value: v, textContent: t })));
  marks.value = localStorage.getItem(`soma-${key}-marks`) || "0";
  const sync = () => { marks.hidden = !box.checked; };
  box.onchange = () => { localStorage.setItem(`soma-${key}-exam`, box.checked ? "1" : "0"); sync(); };
  marks.onchange = () => localStorage.setItem(`soma-${key}-marks`, marks.value);
  anchor.after(sw, marks);
  sync();
  return { exam: () => box.checked, marks: () => +marks.value };
}

async function renderQuick() {
  document.body.classList.add("quick");
  document.title = "Soma · Quick ask";
  const h = await loadHome();
  const last = +localStorage.getItem("soma-quick-course") || (h.courses[0] && h.courses[0].id);
  $("#main").innerHTML = `<div class="quick">
    <div class="row"><select id="qkC" class="grow">${h.courses.map(c => `<option value="${c.id}" ${c.id === last ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
      <label class="switch small"><input type="checkbox" id="qkW" checked><span class="track"></span>Web</label></div>
    <textarea id="qkQ" rows="3" placeholder="${h.courses.length ? "Ask a quick question… (Enter to ask, Ctrl+V pastes a photo)" : "Add a course in Soma first."}"></textarea>
    <div class="thumbs" id="qkT"></div>
    <div class="ans card md" id="qkA"><span class="muted small">Answers appear here. Press Esc to close.</span></div>
    <div class="row" style="justify-content:space-between"><button class="btn small ghost" id="qkOpen">Open in Soma</button><button class="btn primary small" id="qkGo">Ask</button></div></div>`;
  state.pendingImages = [];
  const examOpt = examControls($("#qkW").closest("label"), "quick");
  const add = imageInput($("#qkT"));
  const q = $("#qkQ"); q.focus();
  q.addEventListener("paste", e => { const f = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith("image/")); if (f.length) { e.preventDefault(); add(f); } });
  document.addEventListener("keydown", e => { if (e.key === "Escape") window.close(); });
  const go = async () => {
    const cid = +$("#qkC").value; if (!cid) return;
    localStorage.setItem("soma-quick-course", cid);
    const exam = examOpt.exam();
    if (!q.value.trim() && !state.pendingImages.length) return;
    $("#qkA").innerHTML = spinner(exam ? "Writing an exam answer" : "Thinking");
    try {
      const r = exam
        ? await api(`/api/courses/${cid}/answer`, { question: q.value.trim(), web: $("#qkW").checked, images: state.pendingImages, exam: true, marks: examOpt.marks() })
        : await api(`/api/courses/${cid}/chat`, { text: q.value, web: $("#qkW").checked, images: state.pendingImages });
      $("#qkA").innerHTML = md(r.text); q.value = ""; state.pendingImages = []; add([]);
    }
    catch (e) { $("#qkA").innerHTML = `<span style="color:var(--bad)">${esc(e.message)}</span>`; }
  };
  q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } });
  $("#qkGo").onclick = go;
  $("#qkOpen").onclick = async () => { try { await api("/api/open", { course: +$("#qkC").value }); window.close(); } catch (e) { window.open(`/#t=${TOKEN}&course=${$("#qkC").value}`, "_blank"); } };
}

// ---------------------------------------------------------------- start
(async function start() {
  if (!TOKEN) { $("#main").innerHTML = `<div class="empty" style="padding-top:20vh">Please open Soma from its desktop icon.</div>`; return; }
  try {
    const { settings } = await api("/api/settings");
    state.settings = settings;
    document.documentElement.dataset.theme = settings.theme || "dark";
    if (QUICK) return renderQuick();
    await loadHome();
    const want = +params.get("course");
    if (want && state.home.courses.some(c => c.id === want)) openTab(want); else renderHome();
    history.replaceState(null, "", location.pathname + "#t=" + TOKEN);
    setInterval(() => api("/api/ping").catch(() => { }), 30000);
  } catch (e) { $("#main").innerHTML = `<div class="empty" style="padding-top:20vh">${esc(e.message)}</div>`; }
})();
