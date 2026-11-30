"""
downloader.py — AI-augmented YouTube playlist downloader for Termux / Android.

CLI-first · offline-friendly · zero heavy dependencies.
"""

from __future__ import annotations

import argparse
import difflib
import glob
import json
import os
import re
import sys
import urllib.request

import yt_dlp

# ──────────────────────────────────────────────────────────────────────────────
#  CONFIG  (override with env vars — no code edits needed)
# ──────────────────────────────────────────────────────────────────────────────

BASE_PATH = os.environ.get("MUSIC_DIR", "/storage/emulated/0/Music")

AI_ENABLED    = os.environ.get("AI_ENABLED", "1") == "1"
AI_DEDUPE     = AI_ENABLED and os.environ.get("AI_DEDUPE", "1") == "1"
AI_TAGS       = AI_ENABLED and os.environ.get("AI_TAGS", "1") == "1"
AI_DUPE_RATIO = float(os.environ.get("AI_DUPE_RATIO", "0.92"))

AI_LLM_ENDPOINT = os.environ.get("AI_ENDPOINT", "").strip()
AI_LLM_KEY      = os.environ.get("AI_API_KEY", "").strip()
AI_LLM_MODEL    = os.environ.get("AI_MODEL", "gpt-4o-mini")
AI_LLM_ENABLED  = AI_TAGS and bool(AI_LLM_ENDPOINT and AI_LLM_KEY)


# ──────────────────────────────────────────────────────────────────────────────
#  UI  — tiny ANSI terminal layer
# ──────────────────────────────────────────────────────────────────────────────

class UI:
    _tty = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None

    @staticmethod
    def _c(code, s):
        return f"\033[{code}m{s}\033[0m" if UI._tty else s

    @classmethod
    def dim(cls, s):    return cls._c("2", s)
    @classmethod
    def red(cls, s):    return cls._c("31", s)
    @classmethod
    def green(cls, s):  return cls._c("32", s)
    @classmethod
    def yellow(cls, s): return cls._c("33", s)
    @classmethod
    def blue(cls, s):   return cls._c("36", s)
    @classmethod
    def bold(cls, s):   return cls._c("1", s)

    @classmethod
    def banner(cls):
        print(cls.blue("┌" + "─" * 62 + "┐"))
        print(cls.blue("│") + cls.bold("  ▶  AI-Augmented Playlist Downloader  v2.0").ljust(71) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     target     : {BASE_PATH}").ljust(71) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     ai.dedupe  : {'on' if AI_DEDUPE else 'off'} (ratio {AI_DUPE_RATIO})").ljust(71) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     ai.tagger  : {'on' if AI_TAGS else 'off'}{' + LLM' if AI_LLM_ENABLED else ''}").ljust(71) + cls.blue("│"))
        print(cls.blue("└" + "─" * 62 + "┘"))

    @classmethod
    def ok(cls, m):   print(cls.green("  ✔ ") + m)
    @classmethod
    def warn(cls, m): print(cls.yellow("  ⚠ ") + m)
    @classmethod
    def err(cls, m):  print(cls.red("  ✖ ") + m)
    @classmethod
    def step(cls, m): print(cls.blue("  ▸ ") + m)


# ──────────────────────────────────────────────────────────────────────────────
#  AI  — offline heuristics first, optional LLM second
# ──────────────────────────────────────────────────────────────────────────────

NOISE_RE = re.compile(
    r"\b(official\s*(music\s*)?video|official\s*audio|lyric\s*video|lyrics?|"
    r"visuali[sz]er|audio|hd|hq|4k|8k|mv|m/?v|remaster(ed)?|explicit|clean|"
    r"radio\s*edit|full\s*album|out\s*now|premiere)\b",
    re.IGNORECASE,
)
BRACKET_RE = re.compile(r"[\(\[\{]([^\)\]\}]*)[\)\]\}]")


class AI:
    """Lightweight intelligence layer. No models to download, no GPU."""

    SEPARATORS = (" - ", " – ", " — ", " | ", " // ")

    GENRE_RULES = {
        "lo-fi":     ("lofi", "lo-fi", "chillhop", "study beats", "jazzhop"),
        "phonk":     ("phonk", "drift phonk", "memphis"),
        "trap":      ("trap", "808"),
        "hip-hop":   ("hip hop", "hip-hop", "rap", "freestyle", "cypher"),
        "edm":       ("edm", "house", "techno", "dubstep", "dnb", "drum and bass"),
        "rock":      ("rock", "metal", "punk", "grunge"),
        "pop":       ("pop", "radio edit"),
        "classical": ("classical", "piano", "orchestra", "sonata", "nocturne"),
        "ambient":   ("ambient", "drone", "soundscape"),
        "jazz":      ("jazz", "bebop", "swing"),
    }

    MOOD_RULES = {
        "chill":       ("chill", "relax", "calm", "sleep", "study"),
        "energetic":   ("energy", "hype", "gym", "workout", "party", "banger"),
        "melancholic": ("sad", "lonely", "rain", "tears", "broken"),
        "epic":        ("epic", "cinematic", "trailer", "orchestral"),
    }

    # ── 1. Title cleaning ────────────────────────────────────────────────
    @staticmethod
    def clean_title(raw: str) -> str:
        t = BRACKET_RE.sub(" ", raw or "")
        t = NOISE_RE.sub(" ", t)
        return re.sub(r"\s+", " ", t).strip(" -–—|/")

    # ── 2. Artist / track split with confidence ──────────────────────────
    @staticmethod
    def split_artist_title(raw: str) -> tuple[str, str, float]:
        cleaned = AI.clean_title(raw)
        for sep in AI.SEPARATORS:
            if sep in cleaned:
                left, right = cleaned.split(sep, 1)
                conf = AI._confidence(left.strip(), right.strip())
                if conf >= 0.5:
                    return left.strip(), right.strip(), conf
        return "", cleaned, 0.0

    @staticmethod
    def _confidence(artist: str, track: str) -> float:
        if not artist or not track:
            return 0.0
        score = 0.5
        if 1 < len(artist) <= 40: score += 0.15
        if 1 < len(track) <= 80:  score += 0.15
        if re.search(r"\b(feat|ft|prod)\b", track, re.I): score += 0.05
        if artist.lower() in track.lower():               score -= 0.25
        if len(artist.split()) > 6:                       score -= 0.20
        return round(max(0.0, min(1.0, score)), 2)

    # ── 3. Fuzzy duplicate detection ─────────────────────────────────────
    @staticmethod
    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

    @staticmethod
    def find_duplicates(entries: list[dict], ratio: float = AI_DUPE_RATIO) -> set[str]:
        seen, dupes = [], set()
        for e in entries:
            vid = e.get("id")
            key = AI._norm(AI.clean_title(e.get("title", "")))
            if not vid or not key:
                continue
            for prev_key, _ in seen:
                if difflib.SequenceMatcher(None, key, prev_key).ratio() >= ratio:
                    dupes.add(vid)
                    break
            else:
                seen.append((key, vid))
        return dupes

    # ── 4. Offline genre/mood tagger ─────────────────────────────────────
    @staticmethod
    def tag_text(text: str) -> dict:
        low = (text or "").lower()
        out = {}
        for label, keys in AI.GENRE_RULES.items():
            if any(k in low for k in keys):
                out["genre"] = label
                break
        for label, keys in AI.MOOD_RULES.items():
            if any(k in low for k in keys):
                out["mood"] = label
                break
        return out

    # ── 5. Optional LLM enrichment (OpenAI-compatible) ───────────────────
    @staticmethod
    def llm_tags(text: str) -> dict:
        if not AI_LLM_ENABLED or not text.strip():
            return {}
        body = json.dumps({
            "model": AI_LLM_MODEL,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system",
                 "content": 'Classify music. Reply ONLY with JSON: {"genre": str, "mood": str}. '
                            'Keep each under 20 chars. Use "" if unsure.'},
                {"role": "user", "content": text[:1200]},
            ],
        }).encode()
        req = urllib.request.Request(
            AI_LLM_ENDPOINT, data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {AI_LLM_KEY}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode())
            parsed = json.loads(data["choices"][0]["message"]["content"])
            return {k: v for k, v in parsed.items()
                    if k in ("genre", "mood") and isinstance(v, str) and v}
        except Exception:
            return {}

    # ── 6. Write tags back into the file ─────────────────────────────────
    @staticmethod
    def apply_tags(path: str, info: dict) -> None:
        if not AI_TAGS:
            return
        try:
            text = " ".join(filter(None, (
                info.get("title", ""), info.get("uploader", ""),
                info.get("album", ""), (info.get("description") or "")[:300],
            )))
            tags = AI.tag_text(text)
            if AI_LLM_ENABLED:
                tags.update(AI.llm_tags(text))
            if not tags:
                return

            from mutagen import File as MutagenFile
            audio = MutagenFile(path, easy=True)
            if audio is None:
                return
            if tags.get("genre"): audio["genre"] = [tags["genre"]]
            if tags.get("mood"):  audio["mood"]  = [tags["mood"]]
            audio.save()
        except Exception:
            pass  # tagging is best-effort — never break the download


# ──────────────────────────────────────────────────────────────────────────────
#  DOWNLOAD PIPELINE
# ──────────────────────────────────────────────────────────────────────────────

def _scan_playlist(url: str) -> list[dict]:
    """Flat metadata scan — cheap, no media download."""
    opts = {"quiet": True, "skip_download": True, "ignoreerrors": True,
            "extract_flat": "in_playlist"}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False) or {}
        return info.get("entries") or []
    except Exception:
        return []


def _make_match_filter(skip_ids: set[str]):
    def _filter(info, *, incomplete=False):
        if skip_ids and info.get("id") in skip_ids:
            return f"AI duplicate: {info.get('title')}"
        return None
    return _filter


def _make_pp_hook():
    tagged: set[str] = set()

    def _hook(d):
        if d.get("status") != "finished":
            return
        if d.get("postprocessor") not in ("EmbedThumbnail", "FFmpegMetadata"):
            return
        info = d.get("info_dict") or {}
        path = info.get("filepath") or info.get("_filename") or ""
        if path.lower().endswith(".mp3") and path not in tagged:
            tagged.add(path)
            AI.apply_tags(path, info)

    return _hook


def download_playlist(url: str) -> None:
    os.makedirs(BASE_PATH, exist_ok=True)

    skip_ids: set[str] = set()
    if AI_DEDUPE:
        UI.step("scanning playlist for duplicates…")
        entries = _scan_playlist(url)
        skip_ids = AI.find_duplicates(entries) if entries else set()
        if skip_ids:
            UI.ok(f"AI dropped {UI.bold(str(len(skip_ids)))} duplicate track(s) from {len(entries)}")
        elif entries:
            UI.ok(f"AI verified {len(entries)} unique track(s)")

    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": False,
        "ignoreerrors": True,
        "nooverwrites": True,
        "retries": 10,
        "fragment_retries": 10,

        "outtmpl": (
            f"{BASE_PATH}/%(playlist_title)s/"
            "%(playlist_index)02d - %(artist,uploader)s - %(title)s.%(ext)s"
        ),
        "writethumbnail": True,
        "match_filter": _make_match_filter(skip_ids),
        "postprocessor_hooks": [_make_pp_hook()],

        "postprocessors": [
            {"key": "FFmpegExtractAudio",
             "preferredcodec": "mp3", "preferredquality": "192"},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail", "already_have_thumbnail": False},
        ],
        "postprocessor_args": {
            "EmbedThumbnail": ["-c:v", "mjpeg", "-disposition:v", "attached_pic"],
            "FFmpegMetadata": [
                "-metadata", "album=%(playlist_title)s",
                "-metadata", "track=%(playlist_index)s",
            ],
        },
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        UI.step("downloading… keep Termux in the foreground")
        ydl.download([url])


def cleanup_thumbnails() -> int:
    removed = 0
    for pattern in ("*.webp", "*.jpg", "*.jpeg", "*.png"):
        for f in glob.glob(os.path.join(BASE_PATH, "**", pattern), recursive=True):
            if " - " in os.path.basename(f):
                try:
                    os.remove(f); removed += 1
                except OSError:
                    pass
    return removed


# ──────────────────────────────────────────────────────────────────────────────
#  ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────

def _run(url: str) -> None:
    try:
        download_playlist(url)
        n = cleanup_thumbnails()
        if n:
            UI.ok(f"cleaned {n} stray thumbnail file(s)")
        UI.ok("done — check " + UI.bold(BASE_PATH))
    except Exception as e:
        UI.err(f"failed: {e}")


def main(argv: list[str] | None = None) -> None:
    global AI_DEDUPE, AI_TAGS

    p = argparse.ArgumentParser(prog="downloader", description="AI-augmented playlist downloader")
    p.add_argument("url", nargs="?", help="playlist URL (omit for interactive mode)")
    p.add_argument("--no-ai",     action="store_true", help="disable all AI features")
    p.add_argument("--no-dedupe", action="store_true", help="disable fuzzy dedupe")
    p.add_argument("--no-tags",   action="store_true", help="disable genre/mood tagging")
    a = p.parse_args(argv)

    if a.no_ai:
        AI_DEDUPE = AI_TAGS = False
    if a.no_dedupe: AI_DEDUPE = False
    if a.no_tags:   AI_TAGS   = False

    UI.banner()

    if a.url:
        _run(a.url)
        return

    print(UI.dim("  paste a playlist URL, or type 'q' to quit\n"))
    while True:
        try:
            url = input(UI.blue("  ❯ ") + "URL: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n" + UI.dim("  bye.")); break

        if url.lower() in ("q", "quit", "exit"):
            print(UI.dim("  bye.")); break
        if not url:
            UI.warn("no URL — try again"); continue

        _run(url)
        print()


if __name__ == "__main__":
    main()