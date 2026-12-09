# Soma, your free AI study app

Soma runs on your own laptop. It keeps a tab for each course with your notes, slides and past papers, and helps you study from them: chat, quizzes, answering questions, flashcards, summaries and progress tracking. It's free to use and doesn't need Claude Code or any paid account.

## Download and install (any Windows 10 or 11 laptop)

1. Download **[Soma.zip](https://github.com/bee4real/soma/releases/latest/download/Soma.zip)** (no GitHub account needed). It lands in your Downloads folder. (Or click the green **Code** button → **Download ZIP**; that gives `soma-main.zip` and works the same.)
2. Right-click the zip in Downloads → **Extract All…** → **Extract**.
3. Open the extracted folder (and the **Soma** or **soma-main** folder inside it, if there is one) until you see **Install Soma**, then double-click it. If Windows shows "Windows protected your PC", click *More info* → *Run anyway* (this happens with any app that isn't from the Microsoft Store).
4. Wait 1 to 3 minutes. The installer sets up Python for you if the laptop doesn't have it, puts a **Soma** icon on the desktop and in the Start menu, and opens Soma.
5. Get a free AI key. Soma comes with no keys, so everyone uses their own. The quickest is Groq:
   1. Go to https://console.groq.com/keys and sign in (Google sign-in works).
   2. Click **Create API Key**, type any name (for example `Soma`), and click **Submit**.
   3. Click **Copy** next to the key. Keep it private, like a password.
6. Paste the key into Soma: click the **gear** in the top right of the Soma window, scroll to **AI brain (free)**, open **Fastest answers: Groq key (free)** if it is closed, click in the key box, press **Ctrl+V**, then click **Save**. That's it: ask Soma anything.

Want backups for when Groq hits its daily limit, or to send Soma photos of questions? Add a Gemini or OpenRouter key the same way (see "The AI brain" below).

After that you can delete the zip and the unzipped folder.

**Moving your work to another laptop:** copy the `Documents\Soma` folder over (close Soma first), install Soma there, and paste the folder into `Documents`. Your saved keys come along too (they are in that folder), so only do this between your own laptops.

**Updating:** download Soma.zip again, extract it and run *Install Soma* again. Your courses, progress and keys stay as they are.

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

## The AI brain

All keys are free and need no card. Paste them in Soma under the gear → **AI brain (free)**. One is enough; two or more means Soma never stops when one hits its daily limit.

| Key | Best at | Get it at |
|---|---|---|
| **Groq** (start here) | Fastest. Exam answers in about 10 seconds | https://console.groq.com/keys → *Create API Key* |
| **Gemini** | Photos, PDFs and screenshots | https://aistudio.google.com/apikey → *Create API key* |
| **OpenRouter** | Backup when the others run out | https://openrouter.ai/keys → *Create Key* |

Soma picks the model by itself. For text it tries Groq first, then Gemini, then OpenRouter. Photos go to Gemini. If Gemini's daily allowance runs out, Soma skips it for 20 minutes and uses the others. **Ollama** (https://ollama.com, optional, works offline) is used when there's no internet or when *Offline only* is on.

Web search uses Gemini's Google search when it's available, and otherwise Soma searches the web itself.

**Exam answers:** in Quick ask or *Answer a question*, switch on **Exam answer** and pick the marks. Soma writes an introduction, one point for every 2 marks and a conclusion, sized to the marks.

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
