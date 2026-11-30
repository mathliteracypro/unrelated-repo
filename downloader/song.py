"""
song.py — AI-augmented single-song downloader for Termux / Android.

CLI-first · offline-friendly · zero heavy dependencies.
Companion to downloader.py (same AI + UI layer, tuned for singles).
"""

from __future__ import annotations

import argparse
import difflib
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import yt_dlp

# ──────────────────────────────────────────────────────────────────────────────
#  CONFIG
# ──────────────────────────────────────────────────────────────────────────────

BASE_PATH = os.environ.get("MUSIC_DIR", "/storage/emulated/0/Music")

AI_ENABLED    = os.environ.get("AI_ENABLED", "1") == "1"
AI_TAGS       = AI_ENABLED and os.environ.get("AI_TAGS", "1") == "1"
AI_DUPE       = AI_ENABLED and os.environ.get("AI_DUPE", "1") == "1"
AI_DUPE_RATIO = float(os.environ.get("AI_DUPE_RATIO", "0.92"))

AI_LLM_ENDPOINT = os.environ.get("AI_ENDPOINT", "").strip()
AI_LLM_KEY      = os.environ.get("AI_API_KEY", "").strip()
AI_LLM_MODEL    = os.environ.get("AI_MODEL", "gpt-4o-mini")
AI_LLM_ENABLED  = AI_TAGS and bool(AI_LLM_ENDPOINT and AI_LLM_KEY)


# ──────────────────────────────────────────────────────────────────────────────
#  UI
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
        w = 62
        print(cls.blue("┌" + "─" * w + "┐"))
        print(cls.blue("│") + cls.bold("  ♪  AI-Augmented Song Downloader  v2.0").ljust(w + 9) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     target     : {BASE_PATH}").ljust(w + 9) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     ai.tagger  : {'on' if AI_TAGS else 'off'}{' + LLM' if AI_LLM_ENABLED else ''}").ljust(w + 9) + cls.blue("│"))
        print(cls.blue("│") + cls.dim(f"     ai.local   : {'on' if AI_DUPE else 'off'} (ratio {AI_DUPE_RATIO})").ljust(w + 9) + cls.blue("│"))
        print(cls.blue("└" + "─" * w + "┘"))

    @classmethod
    def ok(cls, m):   print(cls.green("  ✔ ") + m)
    @classmethod
    def warn(cls, m): print(cls.yellow("  ⚠ ") + m)
    @classmethod
    def err(cls, m):  print(cls.red("  ✖ ") + m)
    @classmethod
    def step(cls, m): print(cls.blue("  ▸ ") + m)


# ──────────────────────────────────────────────────────────────────────────────
#  AI
# ──────────────────────────────────────────────────────────────────────────────

NOISE_RE = re.compile(
    r"\b(official\s*(music\s*)?video|official\s*audio|lyric\s*video|lyrics?|"
    r"visuali[sz]er|audio|hd|hq|4k|8k|mv|m/?v|remaster(ed)?|explicit|clean|"
    r"radio\s*edit|full\s*album|out\s*now|premiere)\b",
    re.IGNORECASE,
)
BRACKET_RE = re.compile(r"[\(\[\{]([^\)\]\}]*)[\)\]\}]")


class AI:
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

    @staticmethod
    def clean_title(raw: str) -> str:
        t = BRACKET_RE.sub(" ", raw or "")
        t = NOISE_RE.sub(" ", t)
        return re.sub(r"\s+", " ", t).strip(" -–—|/")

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

    # ── Fuzzy match against already-downloaded files ─────────────────────
    @staticmethod
    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

    @staticmethod
    def find_local_match(title: str, artist: str = "", ratio: float = AI_DUPE_RATIO) -> str | None:
        """Return the path of an existing mp3 that fuzzy-matches the target, else None."""
        candidates = []
        if artist and title:
            candidates.append(AI._norm(f"{artist} {title}"))
        if title:
            candidates.append(AI._norm(title))
        if not candidates:
            return None

        for path in glob.glob(os.path.join(BASE_PATH, "*.mp3")):
            stem = os.path.splitext(os.path.basename(path))[0]
            local = AI._norm(AI.clean_title(stem))
            if not local:
                continue
            for cand in candidates:
                if difflib.SequenceMatcher(None, local, cand).ratio() >= ratio:
                    return path
        return None

    # ── Tagging ──────────────────────────────────────────────────────────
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

    @staticmethod
    def apply_tags(path: str, info: dict) -> None:
        if not AI_TAGS:
            return
        try:
            text = " ".join(filter(None, (
                info.get("title", ""), info.get("uploader", ""),
                (info.get("description") or "")[:300],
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
            pass


# ──────────────────────────────────────────────────────────────────────────────
#  DOWNLOAD PIPELINE
# ──────────────────────────────────────────────────────────────────────────────

def _pp_hook_factory(tagged: set[str] | None = None):
    tagged = tagged if tagged is not None else set()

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


def _peek(url: str) -> dict:
    """Cheap metadata probe — one round-trip, no media download."""
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "noplaylist": True}) as ydl:
            return ydl.extract_info(url, download=False) or {}
    except Exception:
        return {}


def download_song(url: str, *, search: str | None = None, force: bool = False) -> None:
    os.makedirs(BASE_PATH, exist_ok=True)

    target = f"ytsearch1:{search}" if search else url

    # ── AI local-duplicate check ──────────────────────────────────────
    if AI_DUPE and not force:
        UI.step("probing for existing copy…")
        info = _peek(target)
        if info:
            raw_title = info.get("title") or ""
            artist, title, _ = AI.split_artist_title(raw_title)
            artist = artist or info.get("uploader") or ""
            hit = AI.find_local_match(title or raw_title, artist)
            if hit:
                UI.warn(f"already on disk → {UI.bold(os.path.basename(hit))}")
                UI.dim(f"     (use --force to re-download)")
                return
            UI.ok("no local match — downloading")

    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "ignoreerrors": False,      # singles should fail loudly
        "nooverwrites": not force,
        "retries": 10,
        "fragment_retries": 10,

        "outtmpl": f"{BASE_PATH}/%(artist,uploader)s - %(title)s.%(ext)s",

        "writethumbnail": True,
        "postprocessor_hooks": [_pp_hook_factory()],

        "postprocessors": [
            {"key": "FFmpegExtractAudio",
             "preferredcodec": "mp3", "preferredquality": "192"},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail", "already_have_thumbnail": False},
        ],
        "postprocessor_args": {
            "EmbedThumbnail": ["-c:v", "mjpeg", "-disposition:v", "attached_pic"],
        },
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        UI.step("downloading… keep Termux in the foreground")
        ydl.download([target])


def cleanup_thumbnails(since: float | None = None) -> int:
    """Remove orphan thumbnails. If `since` is given, only files modified after it."""
    removed = 0
    for pattern in ("*.webp", "*.jpg", "*.jpeg", "*.png"):
        for f in glob.glob(os.path.join(BASE_PATH, pattern)):
            name = os.path.basename(f)
            if " - " not in name:      # protect user's own images
                continue
            if since is not None:
                try:
                    if os.path.getmtime(f) < since:
                        continue
                except OSError:
                    continue
            try:
                os.remove(f); removed += 1
            except OSError:
                pass
    return removed


# ──────────────────────────────────────────────────────────────────────────────
#  ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────

def _run(url: str | None, search: str | None, force: bool) -> None:
    started = time.time()
    try:
        download_song(url or "", search=search, force=force)
        n = cleanup_thumbnails(since=started)
        if n:
            UI.ok(f"cleaned {n} stray thumbnail file(s)")
        UI.ok("done — check " + UI.bold(BASE_PATH))
    except yt_dlp.utils.DownloadError as e:
        UI.err(f"download failed: {e}")
    except Exception as e:
        UI.err(f"unexpected: {e}")


def main(argv: list[str] | None = None) -> None:
    global AI_TAGS, AI_DUPE

    p = argparse.ArgumentParser(prog="song", description="AI-augmented single-song downloader")
    src = p.add_mutually_exclusive_group()
    src.add_argument("url", nargs="?", help="direct video URL")
    src.add_argument("-s", "--search", metavar="QUERY",
                     help="search YouTube and grab the first match (no URL needed)")
    p.add_argument("-f", "--force",    action="store_true", help="re-download even if a local copy exists")
    p.add_argument("--no-ai",     action="store_true", help="disable all AI features")
    p.add_argument("--no-dedupe", action="store_true", help="disable local-duplicate check")
    p.add_argument("--no-tags",   action="store_true", help="disable genre/mood tagging")
    a = p.parse_args(argv)

    if a.no_ai:
        AI_TAGS = AI_DUPE = False
    if a.no_dedupe: AI_DUPE = False
    if a.no_tags:   AI_TAGS = False

    UI.banner()

    if a.url or a.search:
        _run(a.url, a.search, a.force)
        return

    print(UI.dim("  paste a YouTube URL, or type 'q' to quit\n"))
    while True:
        try:
            url = input(UI.blue("  ❯ ") + "URL: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n" + UI.dim("  bye.")); break

        if url.lower() in ("q", "quit", "exit"):
            print(UI.dim("  bye.")); break
        if not url:
            UI.warn("no URL — try again"); continue

        _run(url, None, a.force)
        print()


if __name__ == "__main__":
    main()