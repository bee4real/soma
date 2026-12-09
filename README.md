# Soma, your free AI study app

Soma runs on your own laptop. It keeps a tab for each course with your notes, slides and past papers, and helps you study from them: chat, quizzes, answering questions, flashcards, summaries and progress tracking. It's free to use and doesn't need Claude Code or any paid account.

## Install (any Windows 10 or 11 laptop)

1. Unzip `Soma.zip` anywhere (Downloads is fine).
2. Double-click **Install Soma**. If Windows shows "Windows protected your PC", click *More info* → *Run anyway* (this happens with any app that isn't from the Microsoft Store).
3. Wait a minute or two. The installer sets up Python for you if the laptop doesn't have it, then puts a **Soma** icon on the desktop and in the Start menu, and opens Soma.
4. In Soma, click the gear (top right) → paste a free **Gemini key** → *Save*.
   Get the key at https://aistudio.google.com/apikey (sign in with Google → *Create API key*). It's free and doesn't need a card.

After that you can delete the unzipped folder. To put Soma on another laptop, copy the same zip over and do the same steps.

**Updating:** unzip the new version and run *Install Soma* again. Your courses and progress stay as they are.

**Uninstalling:** go to *Settings → Apps → Soma → Uninstall*, or run *Uninstall Soma*. It asks before deleting your study data.

## Using Soma

| | |
|---|---|
| **Open Soma** | Click the floating bubble, the desktop icon, or press **Ctrl+Shift+S** from any app |
| **Quick ask** | Press **Ctrl+Shift+Q** for a small question box on top of whatever you're doing |
| **Floating bubble** | Drag it anywhere. Right-click for options. Turn it on or off in Settings → Desktop |
| **New course** | The **+** next to the course tabs |
| **Add materials** | Course tab → Materials → drop in PDFs, Word, PowerPoint, text files or photos, add a web link, or type a note |
| **Chat** | Ask anything. Answers cite the file and page (S1, S2…) and web pages (W1…). Click a tag to open the source |
| **Quiz** | Pick a topic or files, question types, how many and how hard. Retry the ones you missed |
| **Answer a question** | Paste a question or a photo of it. Soma answers from your notes and the web, then rewrites it in natural wording |
| **Flashcards** | Made by AI from your files, or by you. Spaced repetition brings hard cards back sooner |
| **Summaries** | Summary, cheat sheet, key terms or likely exam questions |
| **Progress** | Study streak, quiz scores by topic, weak spots, and days to your exam |

## The AI "brain"

Soma tries these in order (change it in `Documents\Soma\settings.json`):

1. **Google Gemini** with a free key: reads text, PDFs and photos, and searches Google.
2. **Ollama** on the laptop (optional, free, works offline): install from https://ollama.com, then run `ollama pull gemma3:4b` in a terminal. Turn on *Offline only* in Settings to keep everything on the laptop.
3. **OpenRouter** (optional key, has free models).

If Gemini's free daily allowance runs out, Soma switches to Ollama by itself, if it's installed.

## Where things are

- App: `%LOCALAPPDATA%\Programs\Soma`
- Your data: `Documents\Soma` (courses, `soma.db`, `settings.json` with your key). Back up this folder to keep your study data.

## For developers

```
python -m venv .venv && .venv\Scripts\pip install -r requirements.txt pytest
.venv\Scripts\python -m pytest -q        # tests
.venv\Scripts\python run.py --server     # server only, prints the link
```

The code is plain Python (standard-library web server, SQLite with full-text search) and plain JavaScript (`soma/ui`), with no build step.
