# 🎵 music — AI-Augmented Music Downloader for Termux

> **A unified CLI music downloader for Android/Termux**
> Built with ❤️ by **Mr JV SIBANYONI**

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Termux](https://img.shields.io/badge/Platform-Termux%20%7C%20Android-black?logo=android&logoColor=white)](https://termux.dev/)
[![yt-dlp](https://img.shields.io/badge/Powered%20by-yt--dlp-red)](https://github.com/yt-dlp/yt-dlp)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#-license)

---

## 📖 Overview

**`music`** is a powerful, AI-augmented music downloader built specifically for **Termux on Android**. It wraps `yt-dlp` with a smart, fish-style interactive shell, offline heuristics for duplicate detection and tagging, and an optional LLM enrichment layer — all without heavy dependencies.

Download **single songs**, **entire playlists**, or **search & grab** — and let the AI clean up titles, detect duplicates, and auto-tag genre/mood before your files even hit the music folder.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🎯 **Auto-detect** | Bare URLs auto-resolve to song or playlist |
| 🐚 **Fish-style shell** | Inline autosuggestions, prefix completion, ctrl+r fuzzy search, fish-style abbreviations |
| 🎨 **Catppuccin Mocha theme** | Beautiful syntax highlighting for commands, flags, and URLs |
| 🧠 **AI dedupe** | Fuzzy matching (`difflib`) against local library before downloading |
| 🏷️ **Offline tagger** | Genre + mood tagging via rule-based heuristics (no ML model needed) |
| 🤖 **Optional LLM tagging** | OpenAI-compatible endpoint for smarter classification |
| 🖼️ **Embedded thumbnails** | Cover art baked into each MP3 |
| 🎵 **192kbps MP3** | Universal format, playable on every Android music app |
| 📜 **Download history** | Persistent JSONL log with timing + status |
| 🔒 **Wake-lock support** | Prevents Android from sleeping mid-download |
| 🩺 **`doctor` command** | One-shot dependency + environment check |
| ⚙️ **Config persistence** | `music config set KEY=VALUE` writes to `~/.config/music-cli/` |

---

## 📦 Installation

### Prerequisites

- **Termux** installed on Android ([F-Droid recommended](https://f-droid.org/en/packages/com.termux/))
- Storage permission granted: `termux-setup-storage`

### Steps

```bash
# 1. Clone or download the project
git clone https://github.com/your-username/music-cli.git
cd music-cli

# 2. Run the installer
chmod +x install.sh
./install.sh

# 3. Verify
music doctor
```

The `install.sh` script will:
1. Copy `music.py`, `song.py`, `downloader.py`, and `shell.py` to `$PREFIX/bin` (or `~/.local/bin`)
2. Create the `music` wrapper launcher
3. Register a **Termux share handler** so YouTube URLs can be shared directly into `music song`

### Dependencies

```bash
pkg install python ffmpeg -y
pip install -U yt-dlp mutagen prompt_toolkit
```

---

## 🚀 Usage

### Quick Start

```bash
# Interactive shell (recommended)
music

# Auto-detect URL type
music "https://www.youtube.com/watch?v=xxxx"

# Single song
music song "https://youtu.be/xxxx"

# Full playlist
music playlist "https://youtube.com/playlist?list=xxxx"

# Search + grab first match
music search "daft punk around the world"
```

### Interactive Shell

```text
┌──────────────────────────────────────────────────────────────┐
│ ♫  music  ·  AI-augmented downloader  ·  v2.0                │
│ dir    /storage/emulated/0/Music                             │
│ ai     tagger:on  dedupe:on  llm:off                         │
└──────────────────────────────────────────────────────────────┘
  tab ↹ complete · ↑↓ history · ctrl+r search · ctrl+d exit

♪ music ~/music ❯ dl https://youtu.be/dQw4w9WgXcQ
```

#### ⌨️ Shell Keybindings

| Key | Action |
|---|---|
| `Tab ↹` | Complete command / flag / config key (shows descriptions) |
| `↑` / `↓` | Fish-style **prefix** history search |
| `Ctrl+R` | Reverse fuzzy search |
| `Ctrl+L` | Clear screen |
| `Ctrl+C` | Cancel current line |
| `Ctrl+D` | Exit shell |

#### 🔤 Fish-style Abbreviations

Type the short form followed by **space** — it auto-expands:

| Short | Expands to |
|---|---|
| `dl` | `song` |
| `pl` | `playlist` |
| `sr` | `search` |
| `d` | `doctor` |
| `c` | `clean` |
| `h` | `history` |
| `?` | `help` |
| `q` | `exit` |

---

## 🧠 How the AI Layer Works

```
┌──────────────────────────────────────────────────────────────┐
│                    music <url>                               │
└───────────────────────────┬──────────────────────────────────┘
                            │
                ┌───────────▼────────────┐
                │ 1. Probe metadata      │  (yt-dlp flat scan)
                │    title, uploader     │
                └───────────┬────────────┘
                            │
                ┌───────────▼────────────┐
                │ 2. Clean + split title │  (regex noise removal)
                │    "Artist - Track"    │
                └───────────┬────────────┘
                            │
                ┌───────────▼────────────┐
                │ 3. Fuzzy local match   │  (difflib ≥ 0.92)
                │    already downloaded? │
                └───────────┬────────────┘
                            │
              ┌─────────────┴─────────────┐
              │ yes                       │ no
              ▼                           ▼
        ┌───────────┐             ┌──────────────┐
        │  skip ✓   │             │ 4. Download  │
        └───────────┘             │    + tags    │
                                  └──────┬───────┘
                                         │
                              ┌──────────▼──────────┐
                              │ 5. Rule-based tags  │
                              │    + optional LLM   │
                              └─────────────────────┘
```

### 1. Title Cleaning
Strips noise patterns like `(Official Video)`, `[Lyrics]`, `4K`, `Remastered`, `HD`, etc.

### 2. Artist/Track Split
Tries separators (`" - "`, `" | "`, `" // "`) and scores confidence based on:
- Length constraints
- Presence of `feat` / `ft` / `prod`
- Artist repeated in track name (penalty)
- Overly long artist name (penalty)

### 3. Fuzzy Duplicate Detection
Uses `difflib.SequenceMatcher` with a configurable ratio (default `0.92`) against your existing `.mp3` files.

### 4. Rule-Based Genre/Mood Tagger

**Genres:** `lo-fi` · `phonk` · `trap` · `hip-hop` · `edm` · `rock` · `pop` · `classical` · `ambient` · `jazz`

**Moods:** `chill` · `energetic` · `melancholic` · `epic`

### 5. Optional LLM Enrichment
If `AI_ENDPOINT` and `AI_API_KEY` are set, an OpenAI-compatible endpoint classifies the track. The offline tagger always runs first; the LLM just refines.

---

## ⚙️ Configuration

Settings live in `~/.config/music-cli/config.json` (or set as env vars — **env always wins**).

### CLI config commands

```bash
music config show                       # show all settings
music config set MUSIC_DIR=/sdcard/MyMusic
music config set AI_DUPE_RATIO=0.85
music config unset AI_MODEL
music config edit                       # opens $EDITOR
music config path                       # print config file location
```

### Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MUSIC_DIR` | `/storage/emulated/0/Music` | Download target folder |
| `AI_ENABLED` | `1` | Master AI toggle |
| `AI_DEDUPE` | `1` | Fuzzy local duplicate check |
| `AI_TAGS` | `1` | Genre/mood tagging |
| `AI_DUPE_RATIO` | `0.92` | Similarity threshold (0–1) |
| `AI_ENDPOINT` | *(empty)* | OpenAI-compatible LLM URL |
| `AI_API_KEY` | *(empty)* | LLM API key |
| `AI_MODEL` | `gpt-4o-mini` | LLM model name |

---

## 📚 Command Reference

| Command | Description |
|---|---|
| `music` | Launch interactive shell |
| `music <url>` | Auto-detect song vs playlist |
| `music song <url>` | Force single-song download |
| `music playlist <url>` | Force full-playlist download |
| `music search "<query>"` | Search YouTube + download first match |
| `music clean` | Remove orphan thumbnails |
| `music log [-n N]` | Show recent downloads |
| `music doctor` | Dependency + environment check |
| `music config [show\|set\|unset\|edit\|path]` | Manage settings |
| `music update` | `pip install -U yt-dlp` |
| `music open` | Open music folder in file manager |
| `music shell` / `music repl` | Start interactive shell |

### AI Flags (applies to `song` / `playlist` / `search`)

```bash
--no-ai         # disable all AI features
--no-dedupe     # skip duplicate check
--no-tags       # skip genre/mood tagging
--force         # re-download even if local copy exists
```

---

## 📂 Project Structure

```
music-cli/
├── music.py         # Main CLI — arg parsing, config, commands, REPL
├── song.py          # Single-song downloader + AI (dedupe/tagging)
├── downloader.py    # Playlist downloader + AI (dedupe/tagging)
├── shell.py         # Fish-style prompt_toolkit shell
├── install.sh       # Termux installer
└── README.md
```

### Data Paths

| Path | Purpose |
|---|---|
| `~/.config/music-cli/config.json` | Persistent settings |
| `~/.local/share/music-cli/history.jsonl` | Download history |
| `~/.local/share/music-cli/shell_history` | Shell command history |
| `/storage/emulated/0/Music` | Default download target |

---

## 📱 Termux Share Integration

After `install.sh`, you can **share a YouTube URL from any Android app** → choose **Termux** → the URL is passed to `music song` automatically.

The share handler is written to `~/.termux/termux-url-opener`.

---

## 🩺 Troubleshooting

| Problem | Fix |
|---|---|
| `missing dependency: yt_dlp` | `pip install -U yt-dlp` |
| `ffmpeg: missing` | `pkg install ffmpeg -y` |
| Permission denied writing to `/storage/...` | Run `termux-setup-storage` |
| Download stalls when screen off | Acquire wake-lock (`termux-wake-lock`) — handled automatically |
| Thumbnail not embedded | Ensure `ffmpeg` is installed and `mutagen` is available |
| LLM tagging returns nothing | Check `AI_ENDPOINT` / `AI_API_KEY`; offline tagger still works |

Run `music doctor` for a full environment report.

---

## 🎯 Examples

### Download a playlist with default AI
```bash
music playlist "https://youtube.com/playlist?list=PLxxxx"
```

### Force re-download even if it exists
```bash
music song --force "https://youtu.be/xxxx"
```

### Search without a URL
```bash
music search "lo-fi study beats playlist"
```

### Disable AI and use raw filenames
```bash
music song --no-ai "https://youtu.be/xxxx"
```

### Enable LLM tagging via OpenRouter
```bash
music config set AI_ENDPOINT=https://openrouter.ai/api/v1/chat/completions
music config set AI_API_KEY=sk-or-v1-xxxx
music config set AI_MODEL=anthropic/claude-3-haiku
```

### Inspect recent activity
```bash
music log -n 20
```

---

## 🤝 Contributing

Contributions welcome! Please:
1. Fork the repo
2. Create a branch (`git checkout -b feature/amazing`)
3. Commit (`git commit -m 'Add amazing feature'`)
4. Push (`git push origin feature/amazing`)
5. Open a Pull Request

---

## ⚠️ Disclaimer

This tool downloads media from YouTube and other supported platforms. **You are responsible** for ensuring your usage complies with the platform's Terms of Service and copyright laws in your jurisdiction. Intended for personal, offline use of content you have the right to access.

---

## 📜 License

Distributed under the **MIT License**. See `LICENSE` for details.

---

## 🙌 Acknowledgements

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — the download engine
- [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) — the fish-style shell
- [mutagen](https://mutagen.readthedocs.io/) — audio tag writing
- [Catppuccin](https://github.com/catppuccin/catppuccin) — the color palette
- [Termux](https://termux.dev/) — Linux on Android

---

<div align="center">

**Built by [Mr JV SIBANYONI](https://github.com/your-username)**

⭐ If this project saved you time, give it a star! ⭐

</div>