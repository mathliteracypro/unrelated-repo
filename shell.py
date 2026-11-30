"""
shell.py — fish-like interactive shell for the music CLI.

  • inline autosuggestion from history   (fish-style, gray + italic)
  • prefix completion with metadata       (tab ↹ shows descriptions)
  • syntax highlighting                  (URLs, flags, subcommands)
  • persistent history + ctrl+r reverse search
  • fish-style ↑ prefix search           (enable_history_search)
  • fish-style abbreviations             (dl → song, pl → playlist…)
  • Catppuccin-Mocha theme
  • emacs keys, ctrl+l clear, ctrl+d exit
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path
from typing import Callable

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.formatted_text import FormattedText
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.lexers import Lexer
    from prompt_toolkit.styles import Style
    HAS_PTK = True
except ImportError:
    HAS_PTK = False


class ExitRequested(Exception):
    """Raised by execute_fn when the user wants to leave the shell."""


# ── palette: Catppuccin Mocha ────────────────────────────────────────────────
M = {
    "base":"#1e1e2e","mantle":"#181825","crust":"#11111b",
    "surface0":"#313244","surface1":"#45475a","overlay0":"#6c7086",
    "overlay1":"#7f849c","subtext0":"#a6adc8","text":"#cdd6f4",
    "blue":"#89b4fa","sapphire":"#74c7ec","teal":"#94e2d5",
    "green":"#a6e3a1","yellow":"#f9e2af","peach":"#fab387",
    "red":"#f38ba8","mauve":"#cba6f7","pink":"#f5c2e7",
}

THEME = Style.from_dict({
    "prompt.brand":        f"{M['overlay0']}",
    "prompt.cwd":          f"{M['blue']}",
    "prompt.arrow":        f"bold {M['mauve']}",
    "prompt.error":        f"bold {M['red']}",
    "prompt.continuation": f"{M['overlay0']}",

    "auto-suggestion":     f"italic {M['overlay0']}",

    "completion-menu.completion":             f"bg:{M['surface0']} {M['text']}",
    "completion-menu.completion.current":     f"bg:{M['blue']} {M['crust']}",
    "completion-menu.meta.completion":        f"bg:{M['surface0']} {M['overlay1']}",
    "completion-menu.meta.completion.current": f"bg:{M['blue']} {M['crust']}",

    "bottom-toolbar":      f"bg:{M['mantle']} {M['overlay0']}",
    "bottom-toolbar.text": f"bg:{M['mantle']} {M['subtext0']}",

    "cmd":         f"bold {M['blue']}",
    "cmd.valid":   f"bold {M['green']}",
    "cmd.invalid": f"bold {M['red']}",
    "flag":        f"{M['yellow']}",
    "url":         f"{M['teal']} underline",
    "string":      f"{M['pink']}",
    "number":      f"{M['peach']}",
    "keyword":     f"bold {M['mauve']}",
    "comment":     f"italic {M['overlay0']}",
    "text":        f"{M['text']}",
})


# ── vocabulary ───────────────────────────────────────────────────────────────
COMMAND_META = {
    "song":     "download a single song",
    "playlist": "download a full playlist",
    "search":   "search + grab first match",
    "clean":    "remove orphan thumbnails",
    "log":      "show recent downloads",
    "doctor":   "check dependencies",
    "config":   "show / edit config",
    "update":   "pip upgrade yt-dlp",
    "open":     "open music folder",
    "shell":    "interactive shell",
    "repl":     "alias for shell",
    "history":  "command history",
    "help":     "show help",
    "clear":    "clear the screen",
    "exit":     "leave the shell",
    "quit":     "leave the shell",
}

FLAG_META = {
    "--no-ai":     "disable all AI features",
    "--no-dedupe": "disable fuzzy dedupe",
    "--no-tags":   "disable genre/mood tagging",
    "--force":     "re-download even if local copy exists",
    "-f":          "short for --force",
    "-h":          "help",
    "--help":      "help",
    "-V":          "version",
    "--version":   "version",
    "-n":          "limit log entries",
    "--limit":     "limit log entries",
}

CONFIG_ACTIONS = ["show", "set", "unset", "edit", "path"]
CONFIG_KEYS = [
    "MUSIC_DIR", "AI_ENABLED", "AI_DEDUPE", "AI_TAGS",
    "AI_DUPE_RATIO", "AI_ENDPOINT", "AI_API_KEY", "AI_MODEL",
]

# fish-style abbreviations — expand on space
ABBR = {
    "dl": "song", "pl": "playlist", "sr": "search",
    "?": "help", "d": "doctor", "c": "clean",
    "q": "exit", "h": "history",
}

COMMANDS = set(COMMAND_META.keys())
KEYWORDS = {"set", "unset", "show", "edit", "path"}
URL_RE   = re.compile(r"https?://\S+")
FLAG_RE  = re.compile(r"--?[a-zA-Z][\w-]*")


# ── prompt_toolkit components ────────────────────────────────────────────────
if HAS_PTK:

    class MusicLexer(Lexer):
        def lex_document(self, document):
            def get_line(lineno):
                line = document.lines[lineno] if lineno < len(document.lines) else ""
                return self._tokenize(line)
            return get_line

        def _tokenize(self, line):
            if line.lstrip().startswith("#"):
                return [("class:comment", line)]

            tokens = []
            i, n = 0, len(line)
            first_word = True

            while i < n:
                c = line[i]

                if c.isspace():
                    j = i
                    while j < n and line[j].isspace():
                        j += 1
                    tokens.append(("class:text", line[i:j]))
                    i = j
                    continue

                if c in "\"'":
                    j = i + 1
                    while j < n:
                        if line[j] == "\\" and j + 1 < n:
                            j += 2; continue
                        if line[j] == c:
                            j += 1; break
                        j += 1
                    tokens.append(("class:string", line[i:j]))
                    i = j; first_word = False
                    continue

                j = i
                while j < n and not line[j].isspace() and line[j] not in "\"'":
                    j += 1
                word = line[i:j]

                if URL_RE.fullmatch(word):
                    cls = "class:url"
                elif FLAG_RE.fullmatch(word):
                    cls = "class:flag"
                elif first_word:
                    cls = "class:cmd.valid" if word in COMMANDS else "class:cmd.invalid"
                    first_word = False
                elif word in KEYWORDS:
                    cls = "class:keyword"
                elif word in COMMANDS:
                    cls = "class:cmd"
                elif word.isdigit():
                    cls = "class:number"
                else:
                    cls = "class:text"

                tokens.append((cls, word))
                i = j

            return tokens


    class MusicCompleter(Completer):
        def __init__(self, base_path: str):
            self.base_path = base_path

        def get_completions(self, document, complete_event):
            line = document.current_line_before_cursor
            words = line.split()
            is_new_word = line.endswith(" ") or not words
            last = "" if is_new_word else (words[-1] if words else "")

            if not words or (len(words) == 1 and not is_new_word):
                prefix = words[0] if words else ""
                for name, meta in COMMAND_META.items():
                    if name.startswith(prefix):
                        yield Completion(name, start_position=-len(prefix),
                                         display=name, display_meta=meta)

            cmd = words[0] if words else ""

            if is_new_word or last.startswith("-"):
                prefix = last if last.startswith("-") else ""
                for flag, meta in FLAG_META.items():
                    if flag.startswith(prefix):
                        yield Completion(flag, start_position=-len(prefix),
                                         display=flag, display_meta=meta)

            if cmd == "config":
                if len(words) == 2 and not is_new_word:
                    sub = words[1]
                    for act in CONFIG_ACTIONS:
                        if act.startswith(sub):
                            yield Completion(act, start_position=-len(sub),
                                             display=act, display_meta="action")
                elif len(words) >= 2 and words[1] in ("set", "unset"):
                    prefix = "" if is_new_word else last
                    for key in CONFIG_KEYS:
                        cand = key + "="
                        if cand.startswith(prefix) or key.startswith(prefix):
                            yield Completion(cand, start_position=-len(prefix),
                                             display=key, display_meta="config key")

            if cmd == "help" and is_new_word:
                for name, meta in COMMAND_META.items():
                    yield Completion(name, display=name, display_meta=meta)


    def build_keybindings():
        kb = KeyBindings()

        # fish-style abbreviation: expand short word → full word on space
        @kb.add(" ")
        def _(event):
            b = event.current_buffer
            if b.complete_state is not None:
                b.insert_text(" ")
                return
            before = b.document.current_line_before_cursor
            if before and not before.endswith(" "):
                word = before.split()[-1] if before.split() else ""
                if word in ABBR:
                    b.delete_before_cursor(len(word))
                    b.insert_text(ABBR[word] + " ")
                    return
            b.insert_text(" ")

        @kb.add("c-l")
        def _(event):
            event.app.renderer.clear()

        @kb.add("c-d")
        def _(event):
            if event.current_buffer.text:
                event.current_buffer.delete()
            else:
                event.app.exit(exception=EOFError)

        return kb


# ── shell loop ───────────────────────────────────────────────────────────────
def run_shell(execute_fn: Callable[[str], None],
              base_path: str,
              history_file: str) -> None:
    """Fish-like interactive REPL.

    ``execute_fn(line)`` is called with each entered command line.
    It may raise ``ExitRequested`` to leave, or let exceptions bubble
    up for the shell to display as ``✖ <error>``.
    """
    Path(history_file).parent.mkdir(parents=True, exist_ok=True)

    if not HAS_PTK:
        # graceful degradation — plain input()
        while True:
            try:
                line = input("♪ music ❯ ").strip()
            except (EOFError, KeyboardInterrupt):
                print(); return
            if not line:
                continue
            try:
                execute_fn(line)
            except ExitRequested:
                return
            except Exception as e:
                print(f"  \033[31m✖\033[0m {e}")
        return

    state = {"last_status": None}

    def _prompt():
        cwd = os.path.basename(os.getcwd()) or "/"
        arrow_cls = "class:prompt.error" if state["last_status"] == "error" \
                    else "class:prompt.arrow"
        return FormattedText([
            ("class:prompt.brand", "♪ music "),
            ("class:prompt.cwd",   f"~/{cwd} "),
            (arrow_cls,            "❯ "),
        ])

    def _toolbar():
        return FormattedText([
            ("class:bottom-toolbar.text", " emacs "),
            ("class:bottom-toolbar", " · "),
            ("class:bottom-toolbar.text", "tab ↹ complete "),
            ("class:bottom-toolbar", " · "),
            ("class:bottom-toolbar.text", "↑↓ history "),
            ("class:bottom-toolbar", " · "),
            ("class:bottom-toolbar.text", "ctrl+r search "),
            ("class:bottom-toolbar", " · "),
            ("class:bottom-toolbar.text", "ctrl+d exit "),
        ])

    session = PromptSession(
        history=FileHistory(history_file),
        auto_suggest=AutoSuggestFromHistory(),
        completer=MusicCompleter(base_path),
        lexer=MusicLexer(),
        style=THEME,
        key_bindings=build_keybindings(),
        complete_while_typing=True,
        enable_history_search=True,      # fish-style ↑ prefix search
        bottom_toolbar=_toolbar,
        prompt_continuation=FormattedText([("class:prompt.continuation", "  … ")]),
        include_default_pygments_style=False,
        mouse_support=False,
    )

    while True:
        try:
            line = session.prompt(_prompt())
        except KeyboardInterrupt:
            state["last_status"] = None
            continue
        except EOFError:
            print()
            return

        line = line.strip()
        if not line:
            continue

        t0 = time.time()
        try:
            execute_fn(line)
            state["last_status"] = "ok"
        except ExitRequested:
            return
        except SystemExit:
            state["last_status"] = "ok"
        except Exception as e:
            state["last_status"] = "error"
            print(f"  \033[31m✖\033[0m {e}")
        finally:
            elapsed = time.time() - t0
            if elapsed > 0.5:
                print(f"  \033[2m↳ {elapsed:.1f}s\033[0m")