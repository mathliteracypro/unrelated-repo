#!/usr/bin/env python3
"""
music — unified AI-augmented downloader CLI for Termux.

  music                          interactive shell (fish-style)
  music <url>                    auto-detect song vs playlist
  music song <url>               single song
  music playlist <url>           entire playlist
  music search "<query>"         search + download first match
  music shell | repl             force interactive shell
  music clean | log | doctor | config | update | open

Env vars (or `music config set KEY=VAL`) are honoured; env always wins.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

VERSION = "2.0.0"
DEFAULT_MUSIC_DIR = "/storage/emulated/0/Music"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CONFIG_DIR   = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))       / "music-cli"
CONFIG_FILE  = CONFIG_DIR / "config.json"
HISTORY_DIR  = Path(os.environ.get("XDG_DATA_HOME",   str(Path.home() / ".local/share")))  / "music-cli"
HISTORY_FILE = HISTORY_DIR / "history.jsonl"

KNOWN_CMDS = {
    "song", "playlist", "search", "clean", "log", "doctor",
    "config", "update", "open", "shell", "repl",
    "-h", "--help", "-V", "--version",
}


# ── bootstrap config into env (env always wins) ──────────────────────────────
def _load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        data = json.loads(CONFIG_FILE.read_text())
        for k, v in data.items():
            os.environ.setdefault(k, str(v))
        return data
    except Exception:
        return {}

_CFG = _load_config()


# ── lazy imports (doctor must work without yt-dlp installed) ─────────────────
_IMPORT_ERR: str | None = None
try:
    import song          # noqa: E402
    import downloader    # noqa: E402
    UI = song.UI
except ImportError as e:
    _IMPORT_ERR = str(e)
    song = downloader = None

    class UI:  # minimal fallback so --help / doctor still work
        _tty = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
        @classmethod
        def _c(cls, code, s): return f"\033[{code}m{s}\033[0m" if cls._tty else s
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
        def ok(cls, m):   print(cls.green("  ✔ ") + m)
        @classmethod
        def warn(cls, m): print(cls.yellow("  ⚠ ") + m)
        @classmethod
        def err(cls, m):  print(cls.red("  ✖ ") + m)
        @classmethod
        def step(cls, m): print(cls.blue("  ▸ ") + m)


class _ShellExit(Exception):
    """Fallback exit signal when shell.py isn't importable."""


# ── helpers ──────────────────────────────────────────────────────────────────
def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _detect_kind(url: str) -> str:
    u = url.lower()
    if "youtu.be/" in u:      return "song"
    if "v=" in u:             return "song"
    if "playlist?list=" in u: return "playlist"
    if "/playlist" in u:      return "playlist"
    if "list=" in u:          return "playlist"
    return "song"


def _wake_lock():
    if shutil.which("termux-wake-lock"):
        subprocess.run(["termux-wake-lock"], check=False)


def _wake_unlock():
    if shutil.which("termux-wake-unlock"):
        subprocess.run(["termux-wake-unlock"], check=False)


def _apply_flags(args):
    if song is None:
        return
    if getattr(args, "no_ai", False):
        song.AI_TAGS = song.AI_DUPE = False
        downloader.AI_TAGS = downloader.AI_DEDUPE = False
    if getattr(args, "no_dedupe", False):
        song.AI_DUPE = False
        downloader.AI_DEDUPE = False
    if getattr(args, "no_tags", False):
        song.AI_TAGS = False
        downloader.AI_TAGS = False


def _history_append(entry: dict) -> None:
    try:
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        with HISTORY_FILE.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        if HISTORY_FILE.stat().st_size > 512_000:
            keep = HISTORY_FILE.read_text().splitlines()[-500:]
            HISTORY_FILE.write_text("\n".join(keep) + "\n")
    except Exception:
        pass


def _banner():
    w = 62
    bp     = downloader.BASE_PATH if downloader else os.environ.get("MUSIC_DIR", DEFAULT_MUSIC_DIR)
    tags   = "on"  if (song and song.AI_TAGS) else "off"
    dedupe = "on"  if (song and (song.AI_DUPE or downloader.AI_DEDUPE)) else "off"
    llm    = "on"  if (song and song.AI_LLM_ENABLED) else "off"

    def row(text: str, style: str | None = None) -> str:
        paint = getattr(UI, style) if style else (lambda s: s)
        if len(text) > w - 2:
            text = text[:w - 5] + "..."
        pad = w - 1 - len(text)
        return UI.blue("│") + " " + paint(text) + " " * max(0, pad) + UI.blue("│")

    print(UI.blue("┌" + "─" * w + "┐"))
    print(row("♫  music  ·  AI-augmented downloader  ·  v2.0", "bold"))
    print(row(f"dir    {bp}", "dim"))
    print(row(f"ai     tagger:{tags}  dedupe:{dedupe}  llm:{llm}", "dim"))
    print(UI.blue("└" + "─" * w + "┘"))


# ── commands ─────────────────────────────────────────────────────────────────
def cmd_song(args):
    _apply_flags(args)
    _wake_lock()
    t0 = time.time()
    try:
        song.download_song(args.url, search=None, force=args.force)
        n = song.cleanup_thumbnails(since=t0)
        if n:
            UI.ok(f"cleaned {n} stray thumbnail(s)")
        _history_append({"ts": _now(), "kind": "song", "url": args.url,
                         "ok": True, "secs": round(time.time() - t0, 1)})
    except Exception as e:
        _history_append({"ts": _now(), "kind": "song", "url": args.url,
                         "ok": False, "err": str(e)})
        raise
    finally:
        _wake_unlock()


def cmd_search(args):
    _apply_flags(args)
    _wake_lock()
    t0 = time.time()
    try:
        song.download_song("", search=args.query, force=args.force)
        n = song.cleanup_thumbnails(since=t0)
        if n:
            UI.ok(f"cleaned {n} stray thumbnail(s)")
        _history_append({"ts": _now(), "kind": "search", "query": args.query, "ok": True})
    except Exception as e:
        _history_append({"ts": _now(), "kind": "search", "query": args.query,
                         "ok": False, "err": str(e)})
        raise
    finally:
        _wake_unlock()


def cmd_playlist(args):
    _apply_flags(args)
    _wake_lock()
    t0 = time.time()
    try:
        downloader.download_playlist(args.url)
        n = downloader.cleanup_thumbnails()
        if n:
            UI.ok(f"cleaned {n} stray thumbnail(s)")
        _history_append({"ts": _now(), "kind": "playlist", "url": args.url,
                         "ok": True, "secs": round(time.time() - t0, 1)})
    except Exception as e:
        _history_append({"ts": _now(), "kind": "playlist", "url": args.url,
                         "ok": False, "err": str(e)})
        raise
    finally:
        _wake_unlock()


def cmd_clean(args):
    n = song.cleanup_thumbnails()
    UI.ok(f"removed {n} stray thumbnail(s)")


def cmd_log(args):
    if not HISTORY_FILE.exists():
        UI.dim("  (no history yet)")
        return
    lines = HISTORY_FILE.read_text().strip().splitlines()
    if getattr(args, "limit", None):
        lines = lines[-args.limit:]
    for line in lines:
        try:
            e = json.loads(line)
        except Exception:
            continue
        ok     = UI.green("✔") if e.get("ok") else UI.red("✖")
        target = e.get("url") or e.get("query") or ""
        secs   = e.get("secs")
        extra  = f"  {UI.dim(f'({secs}s)')}" if secs is not None else ""
        print(f"  {ok} {UI.dim(e.get('ts', ''))}  {e.get('kind', '?'):<8} {target}{extra}")


def cmd_doctor(args):
    UI.step("checking environment…")
    checks = []

    v = sys.version_info
    checks.append(("python", f"{v.major}.{v.minor}.{v.micro}", v >= (3, 9)))

    ff = shutil.which("ffmpeg")
    checks.append(("ffmpeg", ff or "missing", bool(ff)))

    try:
        import yt_dlp
        checks.append(("yt-dlp", yt_dlp.version.__version__, True))
    except Exception as e:
        checks.append(("yt-dlp", f"missing ({e})", False))

    try:
        import mutagen
        checks.append(("mutagen", mutagen.version_string, True))
    except Exception:
        checks.append(("mutagen", "missing (tagging disabled)", False))

    try:
        import prompt_toolkit
        checks.append(("prompt_tk", prompt_toolkit.__version__, True))
    except Exception:
        checks.append(("prompt_tk", "missing (plain REPL)", False))

    bp = Path(os.environ.get("MUSIC_DIR", DEFAULT_MUSIC_DIR))
    ok_dir = bp.exists() and os.access(bp, os.W_OK)
    checks.append(("music dir", str(bp), ok_dir))

    wl = shutil.which("termux-wake-lock")
    checks.append(("wake-lock", wl or "n/a (not Termux)", True))

    if song is not None:
        checks.append(("ai.llm", "on" if song.AI_LLM_ENABLED else "off", True))

    for name, val, ok in checks:
        icon = UI.green("✔") if ok else UI.yellow("⚠")
        print(f"  {icon} {name:<10} {val}")

    hard_fail = any(not ok for name, _, ok in checks if name not in ("mutagen", "prompt_tk", "ai.llm"))
    if hard_fail:
        print()
        UI.dim("  fix: pkg install python ffmpeg -y && pip install -U yt-dlp mutagen prompt_toolkit")


def cmd_config(args):
    action = getattr(args, "action", None) or "show"
    kv     = getattr(args, "kv", None)

    if action == "show":
        UI.step(f"config file: {CONFIG_FILE}")
        if not _CFG:
            UI.dim("  (empty — using defaults)")
        for k, v in sorted(_CFG.items()):
            print(f"  {k} = {v}")
        print()
        UI.step("effective settings")
        for k in ("MUSIC_DIR", "AI_ENABLED", "AI_DEDUPE", "AI_TAGS",
                  "AI_DUPE_RATIO", "AI_ENDPOINT", "AI_MODEL"):
            print(f"  {k} = {os.environ.get(k, UI.dim('(default)'))}")

    elif action == "set":
        if not kv or "=" not in kv:
            UI.err("usage: music config set KEY=VALUE")
            return 1
        k, v = kv.split("=", 1)
        _CFG[k] = v
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(_CFG, indent=2))
        UI.ok(f"saved {k}={v} → {CONFIG_FILE}")

    elif action == "unset":
        if kv in _CFG:
            del _CFG[kv]
            CONFIG_FILE.write_text(json.dumps(_CFG, indent=2))
            UI.ok(f"removed {kv}")
        else:
            UI.warn(f"{kv} not set")

    elif action == "edit":
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.touch()
        subprocess.run([os.environ.get("EDITOR", "nano"), str(CONFIG_FILE)])

    elif action == "path":
        print(CONFIG_FILE)


def cmd_update(args):
    UI.step("updating yt-dlp…")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"], check=True)
        UI.ok("yt-dlp updated")
    except subprocess.CalledProcessError as e:
        UI.err(f"pip failed: {e}")


def cmd_open(args):
    path = os.environ.get("MUSIC_DIR", DEFAULT_MUSIC_DIR)
    if shutil.which("termux-open"):
        subprocess.run(["termux-open", path], check=False)
    elif shutil.which("xdg-open"):
        subprocess.run(["xdg-open", path], check=False)
    else:
        UI.warn(f"no opener found — files are at {path}")


# ── help / shell ─────────────────────────────────────────────────────────────
def _print_help() -> None:
    UI.step("commands")
    rows = [
        ("song     <url>",                      "download a single song"),
        ("playlist <url>",                      "download a full playlist"),
        ("search   <query>",                    "search + grab first match"),
        ("clean",                               "remove orphan thumbnails"),
        ("log      [-n N]",                     "show recent downloads"),
        ("doctor",                              "check dependencies"),
        ("config   [show|set|unset|edit|path]", "manage settings"),
        ("update",                              "pip upgrade yt-dlp"),
        ("open",                                "open music folder"),
        ("history",                             "command history"),
        ("help",                                "this message"),
        ("clear",                               "clear screen"),
        ("exit | quit | q",                     "leave the shell"),
    ]
    for name, desc in rows:
        padded = name + " " * max(0, 44 - len(name))
        print(f"  {UI.bold(padded)} {UI.dim(desc)}")

    print()
    UI.step("abbreviations (expand on space)")
    for short, full in [("dl", "song"), ("pl", "playlist"), ("sr", "search"),
                        ("d", "doctor"), ("c", "clean"), ("h", "history"),
                        ("?", "help"), ("q", "exit")]:
        print(f"  {UI.bold(short):<6} → {UI.green(full)}")

    print()
    UI.step("keys")
    for k, d in [
        ("tab ↹",  "complete (shows descriptions)"),
        ("↑ ↓",    "prefix history search (fish-style)"),
        ("ctrl+r", "reverse fuzzy search"),
        ("ctrl+l", "clear screen"),
        ("ctrl+c", "cancel line"),
        ("ctrl+d", "exit"),
    ]:
        padded = k + " " * max(0, 10 - len(k))
        print(f"  {UI.bold(padded)} {UI.dim(d)}")


def cmd_repl(args):
    # Resolve the shell backend (prompt_toolkit) — fall back to input() if missing.
    try:
        from shell import run_shell as _run_shell, ExitRequested as _ExitSignal
        HAVE_SHELL = True
    except ImportError:
        _run_shell = None
        _ExitSignal = _ShellExit
        HAVE_SHELL = False

    _banner()
    if HAVE_SHELL:
        print(UI.dim("  tab ↹ complete · ↑↓ history · ctrl+r search · ctrl+d exit\n"))
    else:
        print(UI.dim("  (plain mode — install prompt_toolkit for fish-style completion)\n"))

    def execute(line: str) -> None:
        # strip optional leading "music " that users naturally type
        parts = line.split(None, 1)
        if parts and parts[0] == "music":
            line = parts[1] if len(parts) > 1 else ""
        line = line.strip()
        if not line:
            return

        low = line.lower()
        if low in ("exit", "quit", "q"):
            raise _ExitSignal()
        if low in ("help", "?"):
            _print_help()
            return
        if low == "clear":
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.flush()
            return
        if low == "history":
            cmd_log(argparse.Namespace(limit=20))
            return
        if low in ("shell", "repl"):
            UI.warn("already in shell")
            return

        try:
            argv = shlex.split(line)
        except ValueError as e:
            UI.err(f"parse error: {e}")
            return

        try:
            main(argv)
        except SystemExit:
            pass  # argparse already printed usage/errors

    if HAVE_SHELL:
        try:
            _run_shell(
                execute_fn=execute,
                base_path=os.environ.get("MUSIC_DIR", DEFAULT_MUSIC_DIR),
                history_file=str(HISTORY_DIR / "shell_history"),
            )
        except _ExitSignal:
            pass
    else:
        while True:
            try:
                line = input("♪ music ❯ ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                execute(line)
            except _ExitSignal:
                break
            except Exception as e:
                UI.err(str(e))

    print(UI.dim("  bye."))


# ── parser ───────────────────────────────────────────────────────────────────
def _add_ai_flags(p):
    p.add_argument("--no-ai",     action="store_true", help="disable all AI features")
    p.add_argument("--no-dedupe", action="store_true", help="disable fuzzy dedupe")
    p.add_argument("--no-tags",   action="store_true", help="disable genre/mood tagging")


def build_parser():
    p = argparse.ArgumentParser(
        prog="music",
        description="AI-augmented music downloader (Termux CLI)",
        epilog=(
            "examples:\n"
            "  music                          interactive shell\n"
            "  music <url>                    auto-detect song vs playlist\n"
            "  music song <url>               force single song\n"
            "  music playlist <url>           force playlist\n"
            "  music search 'daft punk'       grab first search match\n"
            "  music clean                    remove orphan thumbnails\n"
            "  music log -n 10                recent downloads\n"
            "  music doctor                   dependency check\n"
            "  music config set MUSIC_DIR=/x  persist a setting\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("-V", "--version", action="version", version=f"music {VERSION}")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("song", help="download a single song")
    s.add_argument("url")
    s.add_argument("-f", "--force", action="store_true")
    _add_ai_flags(s)
    s.set_defaults(func=cmd_song)

    pl = sub.add_parser("playlist", help="download a full playlist")
    pl.add_argument("url")
    _add_ai_flags(pl)
    pl.set_defaults(func=cmd_playlist)

    se = sub.add_parser("search", help="search + download first match")
    se.add_argument("query")
    se.add_argument("-f", "--force", action="store_true")
    _add_ai_flags(se)
    se.set_defaults(func=cmd_search)

    sub.add_parser("clean", help="remove orphan thumbnails").set_defaults(func=cmd_clean)

    l = sub.add_parser("log", help="show recent downloads")
    l.add_argument("-n", "--limit", type=int, default=20)
    l.set_defaults(func=cmd_log)

    sub.add_parser("doctor", help="dependency + env check").set_defaults(func=cmd_doctor)

    cf = sub.add_parser("config", help="show / edit configuration")
    cf.add_argument("action", nargs="?",
                    choices=["show", "set", "unset", "edit", "path"], default="show")
    cf.add_argument("kv", nargs="?", help="KEY=VALUE for set/unset")
    cf.set_defaults(func=cmd_config)

    sub.add_parser("update", help="pip upgrade yt-dlp").set_defaults(func=cmd_update)
    sub.add_parser("open",   help="open music folder").set_defaults(func=cmd_open)

    sh = sub.add_parser("shell", help="interactive shell")
    _add_ai_flags(sh)
    sh.set_defaults(func=cmd_repl)

    rp = sub.add_parser("repl", help="alias for shell")
    _add_ai_flags(rp)
    rp.set_defaults(func=cmd_repl)

    return p


# ── entrypoint ───────────────────────────────────────────────────────────────
def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # bare URL → auto-detect kind
    if argv and not argv[0].startswith("-") and argv[0] not in KNOWN_CMDS:
        if _IMPORT_ERR:
            UI.err(f"missing dependency: {_IMPORT_ERR}")
            print("  fix: pkg install python ffmpeg -y && pip install -U yt-dlp mutagen prompt_toolkit")
            return 1
        flags = {a.lstrip("-").replace("-", "_"): True
                 for a in argv[1:] if a.startswith("--")}
        ns = argparse.Namespace(
            url=argv[0], force=flags.get("force", False),
            no_ai=flags.get("no_ai", False),
            no_dedupe=flags.get("no_dedupe", False),
            no_tags=flags.get("no_tags", False),
        )
        try:
            (cmd_playlist if _detect_kind(ns.url) == "playlist" else cmd_song)(ns)
        except KeyboardInterrupt:
            return 130
        except Exception as e:
            UI.err(f"{type(e).__name__}: {e}")
            return 1
        return 0

    p = build_parser()
    args = p.parse_args(argv)

    if not getattr(args, "func", None):
        if _IMPORT_ERR:
            UI.err(f"missing dependency: {_IMPORT_ERR}")
            print("  fix: pkg install python ffmpeg -y && pip install -U yt-dlp mutagen prompt_toolkit")
            return 1
        try:
            cmd_repl(argparse.Namespace())
        except Exception as e:
            UI.err(str(e))
            return 1
        return 0

    try:
        r = args.func(args)
        return int(r) if isinstance(r, int) else 0
    except KeyboardInterrupt:
        print()
        return 130
    except Exception as e:
        UI.err(f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())