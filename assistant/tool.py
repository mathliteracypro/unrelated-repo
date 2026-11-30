#!/usr/bin/env python3
"""
Termux AI CLI Agent — via OpenRouter
- One-shot:    python tool.py "task"
- Interactive: python tool.py
"""

import os
import sys
import json
import subprocess
import requests

# ── .env loader (anchored to script dir) ───────────────
def load_dotenv(path):
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(SCRIPT_DIR, ".env"))

# ── Config ─────────────────────────────────────────────
API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
if not API_KEY or not API_KEY.startswith("sk-or-"):
    print("\033[1;31m[ERROR] OPENROUTER_API_KEY missing or invalid.\033[0m")
    print(f"  Got: {API_KEY[:12]!r}... (len={len(API_KEY)})")
    print(f"  Check {SCRIPT_DIR}/.env has: OPENROUTER_API_KEY=sk-or-v1-...")
    sys.exit(1)

MODEL = "baidu/ernie-5.5-flash-preview:free"
MAX_STEPS = 15          # per-turn agent loop cap
MAX_HISTORY = 40        # messages kept in interactive mode
TIMEOUT_SHELL = 60
TIMEOUT_HTTP = 120
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "HTTP-Referer": "https://termux.local",
    "X-Title": "termux-cli-agent",
}

SYSTEM_PROMPT = (
    "You are a Termux CLI assistant running on Android. "
    "Use tools step by step. Keep commands small and safe. "
    "Reply with a summary starting with 'DONE:' when finished."
)

# ── Tools ──────────────────────────────────────────────
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Execute a shell command in Termux. Use for git, ls, cat, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run"}
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file's contents.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
]

BLOCKED = ["rm -rf /", "sudo ", "mkfs", "> /dev/sda", "dd if=", ":(){", "chmod -R 777 /"]

# ── Tool executor ──────────────────────────────────────
def execute_tool(name, args):
    if name == "run_shell":
        cmd = args.get("command", "")
        if any(b in cmd for b in BLOCKED):
            return "BLOCKED: dangerous command pattern detected"
        try:
            r = subprocess.run(
                cmd, shell=True, capture_output=True,
                text=True, timeout=TIMEOUT_SHELL,
            )
            out = f"exit={r.returncode}\nstdout:\n{r.stdout.strip() or '(empty)'}"
            if r.stderr.strip():
                out += f"\nstderr:\n{r.stderr.strip()}"
            return out[:8000]
        except subprocess.TimeoutExpired:
            return f"ERROR: command timed out ({TIMEOUT_SHELL}s)"
        except Exception as e:
            return f"ERROR: {e}"

    if name == "read_file":
        try:
            with open(args.get("path", ""), "r", errors="replace") as f:
                return f.read(8000) or "(empty file)"
        except Exception as e:
            return f"ERROR: {e}"

    return f"UNKNOWN TOOL: {name}"

# ── OpenRouter call ────────────────────────────────────
def call_openrouter(messages):
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "temperature": 0.2,
    }
    resp = requests.post(
        ENDPOINT, headers=HEADERS, json=payload, timeout=TIMEOUT_HTTP
    )
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    if "choices" not in data:
        raise RuntimeError(f"Bad response: {json.dumps(data)[:500]}")
    return data["choices"][0]["message"]

# ── UI helpers ─────────────────────────────────────────
def print_header(task):
    print("\033[1;36m" + "═" * 48 + "\033[0m")
    print(f"\033[1;33m🤖 {MODEL}\033[0m")
    print(f"\033[2m📋 {task[:80]}{'…' if len(task) > 80 else ''}\033[0m")
    print("\033[1;36m" + "═" * 48 + "\033[0m\n")

# ── One agent turn (used by both modes) ────────────────
def run_turn(messages):
    """Run the tool-call loop for the last user message.
    Mutates `messages` in place. Returns when model gives final answer
    or MAX_STEPS is reached."""
    for _ in range(MAX_STEPS):
        try:
            msg = call_openrouter(messages)
        except Exception as e:
            print(f"\033[1;31m[API ERROR] {e}\033[0m")
            return

        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []

        if not tool_calls:
            print(f"\n\033[1;32m✅ {msg.get('content', '(no content)')}\033[0m\n")
            return

        for call in tool_calls:
            fn = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"])
            except Exception:
                args = {}
            preview = args.get("command") or args.get("path") or ""
            print(f"\033[1;34m🔧 {fn}\033[0m  \033[2m{preview[:70]}\033[0m")
            result = execute_tool(fn, args)
            print(f"   \033[2m→ {result.split(chr(10))[0][:100]}\033[0m")
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": result,
            })

    print("\033[1;31m⚠️  Max steps reached, stopping this turn.\033[0m\n")

# ── One-shot mode ──────────────────────────────────────
def run_once(task):
    print_header(task)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    run_turn(messages)

# ── Interactive mode ───────────────────────────────────
def chat_loop():
    print_header("interactive mode — type 'exit' or Ctrl-D to quit")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    while True:
        try:
            user_input = input("\033[1;35m❯ \033[0m").strip()
        except EOFError:
            print("\n\033[2mbye\033[0m")
            break
        except KeyboardInterrupt:
            print("\n\033[2m(use 'exit' or Ctrl-D to quit)\033[0m")
            continue

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", ":q"):
            print("\033[2mbye\033[0m")
            break

        messages.append({"role": "user", "content": user_input})

        # Trim history: keep system + last MAX_HISTORY messages
        if len(messages) > MAX_HISTORY + 1:
            messages = [messages[0]] + messages[-MAX_HISTORY:]

        run_turn(messages)

# ── Entry point ────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_once(" ".join(sys.argv[1:]))
    else:
        chat_loop()