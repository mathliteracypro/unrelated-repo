# 🧰 Termux AI Toolkit by Mr JV SIBANYONI

> **Two powerful, AI-augmented CLIs for Termux on Android**
> Built with ❤️ by **Mr JV SIBANYONI**

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Termux](https://img.shields.io/badge/Platform-Termux%20%7C%20Android-black?logo=android&logoColor=white)](https://termux.dev/)
[![OpenRouter](https://img.shields.io/badge/Powered%20by-OpenRouter-orange)](https://openrouter.ai/)
[![yt-dlp](https://img.shields.io/badge/Powered%20by-yt--dlp-red)](https://github.com/yt-dlp/yt-dlp)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#-license)

---

## 📖 What Is This?

This repository is a small **toolkit** of AI-augmented command-line utilities designed to run on **Termux for Android**. Each folder is an independent, self-contained project with its own installer, dependencies, and README.

```
termux-ai-toolkit/
├── Mychatbot/        # 🤖 AI CLI agent (OpenRouter + tool-calling)
└── music/            # 🎵 AI-augmented music downloader (yt-dlp)
```

Both tools share the same philosophy:

- **Offline-first** — heuristics and local logic before any network call
- **No heavy dependencies** — pure Python wherever possible
- **Termux-native** — wake-locks, share handlers, storage-aware
- **Bring-your-own-key** — no bundled credentials, no telemetry
- **Human-readable output** — colored, structured, and honest about failures

---

## 🧭 Which Folder Do I Want?

| I want to… | Use | Folder |
|---|---|---|
| Ask an AI to run shell commands / read files for me | **Mychatbot** | [`./Mychatbot`](./Mychatbot) |
| Download songs, playlists, or search YouTube | **music** | [`./music`](./music) |
| Automate multi-step CLI tasks with an agent | **Mychatbot** | [`./Mychatbot`](./Mychatbot) |
| Auto-tag my music library with genre/mood | **music** | [`./music`](./music) |
| Combine both (e.g. agent manages my music) | Both | both folders |

---

# 🤖 Mychatbot

> **A Termux AI CLI agent powered by OpenRouter — the model *thinks*, then *does*.**

### What it is

`Mychatbot` is an **agentic** assistant. It sends your task to an LLM (via OpenRouter) along with tool definitions; the model decides which tools to call, and the CLI executes them locally in a loop until the task is done. It can run shell commands and read files — step by step, up to 15 iterations per turn.

### Highlights

- 🔁 **Two modes** — one-shot (`tool.py "task"`) or interactive chat
- 🛠️ **Tool-calling** — real `run_shell` + `read_file` execution
- 🧠 **Multi-step reasoning** — agent loop caps at 15 steps/turn
- 🛡️ **Safety guards** — blocks `rm -rf /`, `sudo`, `mkfs`, fork bombs, etc.
- ⏱️ **Timeouts** — 60s shell / 120s HTTP
- 📜 **Context history** — 40-message window in interactive mode
- 🎨 **ANSI-styled** output
- 🔑 **`.env` support** — key anchored to script directory

### Requirements

- **Termux** installed on Android
- An **OpenRouter API key** → [openrouter.ai/keys](https://openrouter.ai/keys)

### Quick start

```bash
cd Mychatbot
chmod +x install.sh
./install.sh

echo "OPENROUTER_API_KEY=sk-or-v1-xxxxx" > .env

# One-shot
python tool.py "list all .py files and show the first 20 lines of each"

# Interactive
python tool.py
```

### How it works

```
 You ──▶ Mychatbot (agent loop) ──▶ OpenRouter API
                    │
        tool_calls ◀┘
                    ▼
             run_shell / read_file
                    │ results
                    ▼
             Final "DONE: ..." answer
```

### Safety notes

This tool executes **AI-generated shell commands**. Guards exist, but **you are responsible** for what runs on your device. Review outputs; don't paste untrusted URLs into it.

📖 **Full documentation → [`./Mychatbot/README.md`](./Mychatbot/README.md)**

---

# 🎵 music — AI-Augmented Music Downloader

> **A unified CLI music downloader for Termux, with fuzzy dedupe and auto-tagging.**

### What it is

`music` wraps `yt-dlp` with a **fish-style interactive shell**, an **AI layer** for offline duplicate detection and genre/mood tagging, and an optional LLM enrichment hook. It handles single songs, full playlists, or search-and-grab — all with one command.

### Highlights

- 🎯 **Auto-detect** — bare URLs resolve to song or playlist
- 🐚 **Fish-style shell** — autosuggest, prefix completion, `Ctrl+R` fuzzy search
- 🎨 **Catppuccin Mocha** syntax highlighting
- 🧠 **Fuzzy dedupe** — `difflib` at 0.92 ratio against your library
- 🏷️ **Offline tagger** — genre + mood by rules; no ML model needed
- 🤖 **Optional LLM tagger** — OpenAI-compatible endpoint
- 🖼️ **Embedded thumbnails** — cover art baked into MP3s
- 🎵 **192 kbps MP3** — plays everywhere on Android
- 📜 **JSONL history** — timings, URLs, status
- 🔒 **Wake-lock** — no sleep mid-download
- 🩺 **`doctor`** — one-shot dependency check
- 📱 **Share target** — send a YouTube URL from any app

### Requirements

- **Termux** + storage permission (`termux-setup-storage`)
- `python`, `ffmpeg`, `yt-dlp`, `mutagen`, `prompt_toolkit`

### Quick start

```bash
cd music
chmod +x install.sh
./install.sh
music doctor
```

Then:

```bash
music                                 # interactive shell
music "https://youtu.be/xxxx"         # auto-detect
music song "https://youtu.be/xxxx"    # single song
music playlist "https://..."          # full playlist
music search "daft punk"              # grab first match
```

### How the AI layer works

```
URL ──▶ probe title ──▶ clean noise ──▶ split artist/track
                                            │
                              ┌─────────────┴─────────────┐
                              │                           │
                         fuzzy match                  no match
                         (≥ 0.92)                        │
                              │                           ▼
                            skip ✓               download + rule tags
                                                  + optional LLM tags
```

The rule-based tagger covers **genres** (`lo-fi`, `phonk`, `trap`, `hip-hop`, `edm`, `rock`, `pop`, `classical`, `ambient`, `jazz`) and **moods** (`chill`, `energetic`, `melancholic`, `epic`). LLM is layered on top only if you configure it.

### Config

Settings live in `~/.config/music-cli/config.json`; **env vars always win**.

```bash
music config set MUSIC_DIR=/sdcard/MyMusic
music config set AI_DUPE_RATIO=0.85
music config show
```

Key env vars: `MUSIC_DIR` · `AI_ENABLED` · `AI_DEDUPE` · `AI_TAGS` · `AI_DUPE_RATIO` · `AI_ENDPOINT` · `AI_API_KEY` · `AI_MODEL`.

### Flags

```bash
--no-ai        # disable all AI
--no-dedupe    # skip duplicate check
--no-tags      # skip tagging
--force        # re-download even if local copy exists
```

📖 **Full documentation → [`./music/README.md`](./music/README.md)**

---

## 🗂️ Shared Design Principles

Both folders follow the same conventions, so once you learn one, the other feels familiar.

### Project layout

```
<tool>/
├── *.py            # Source (CLI + logic)
├── install.sh      # Termux installer
├── .env            # Secrets (gitignored)
└── README.md
```

### Color-coded output

| Icon | Meaning |
|---|---|
| ✔ | success |
| ⚠ | warning |
| ✖ | error |
| ▸ | step in progress |

### Safety rules

- **No commands run without your prompt** (Mychatbot asks before each tool call)
- **Dangerous patterns blocked** (`rm -rf /`, `sudo`, `mkfs`, fork bombs)
- **Timeouts on every network call**
- **No data leaves your device** except what you explicitly send to an LLM

### Secrets

- **Never commit `.env`** or `~/.config/music-cli/config.json` if it contains keys
- `.env` is anchored to the script directory (Mychatbot) — no accidental parent-dir pickup

### Dependencies

| Tool | Deps |
|---|---|
| Mychatbot | `requests` |
| music | `yt-dlp`, `mutagen`, `prompt_toolkit`, `ffmpeg` (system) |

---

## 🛠️ Suggested Setup Order

If you're new to the toolkit, install them in this order:

```bash
# 1. Update Termux once
pkg update -y && pkg upgrade -y
pkg install -y python git ffmpeg

# 2. Install Mychatbot
cd Mychatbot && ./install.sh
echo "OPENROUTER_API_KEY=sk-or-v1-xxxxx" > .env

# 3. Install music
cd ../music && ./install.sh && music doctor
```

Then you can **combine** them — e.g. ask Mychatbot to run `music playlist <url>` for you:

```bash
python Mychatbot/tool.py "download this playlist: https://youtube.com/playlist?list=xxxx"
```

The agent will execute `music playlist ...` via `run_shell` and report back.

---

## 🐛 Troubleshooting

| Symptom | Fix |
|---|---|
| `OPENROUTER_API_KEY missing or invalid` | Create `.env` next to `tool.py`; key must start with `sk-or-` |
| `HTTP 401` / `HTTP 429` from OpenRouter | Invalid or rate-limited key → regenerate at openrouter.ai/keys |
| `missing dependency: yt_dlp` | `pip install -U yt-dlp mutagen prompt_toolkit` |
| `ffmpeg: missing` | `pkg install ffmpeg -y` |
| Permission denied writing music | Run `termux-setup-storage` |
| Download stalls when screen off | `music` acquires wake-lock automatically; Mychatbot does not |
| Fish-shell features missing | `pip install prompt_toolkit` |

---

## ⚠️ Disclaimer

Both tools run AI-generated or user-supplied commands and download media from third-party platforms.

- **Mychatbot** executes shell commands on your device. Guards exist, but **you own the risk**.
- **music** downloads from YouTube et al. **You are responsible** for complying with each platform's ToS and copyright law in your jurisdiction.

Intended for personal, offline use of content you have the right to access.

---

## 📜 License

Both projects are distributed under the **MIT License**. See each folder's `LICENSE` for details.

---

## 🙌 Acknowledgements

- [OpenRouter](https://openrouter.ai/) — unified LLM API
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — the download engine
- [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) — fish-style shell
- [mutagen](https://mutagen.readthedocs.io/) — audio tags
- [Catppuccin](https://github.com/catppuccin/catppuccin) — the palette
- [Termux](https://termux.dev/) — Linux on Android

---

<div align="center">

**Built by [Mr JV SIBANYONI](https://github.com/your-username)**

⭐ If these tools helped you, give the repo a star! ⭐

</div>