# 🤖 Mychatbot

> **A Termux AI CLI Agent powered by OpenRouter**
> Built with ❤️ by **Mr JV SIBANYONI**

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Termux](https://img.shields.io/badge/Platform-Termux%20%7C%20Android-black?logo=android&logoColor=white)](https://termux.dev/)
[![OpenRouter](https://img.shields.io/badge/Powered%20by-OpenRouter-orange)](https://openrouter.ai/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#-license)

---

## 📖 Overview

**Mychatbot** is a lightweight, agentic AI command-line assistant designed to run directly inside **Termux on Android**. It connects to the [OpenRouter API](https://openrouter.ai/) to leverage powerful language models and gives them **real tool-calling capabilities** — meaning it can actually run shell commands and read files on your device, step by step, until the task is complete.

Instead of just *talking*, Mychatbot *does*. Ask it to check your git status, inspect a log file, or scaffold a project — and watch it reason, execute, and report back.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🔁 **Two Modes** | One-shot execution (`python tool.py "task"`) or interactive chat loop |
| 🛠️ **Tool Calling** | Real `run_shell` and `read_file` tools executed locally |
| 🧠 **Multi-Step Reasoning** | Agent loop runs up to 15 steps per turn to complete a task |
| 🛡️ **Safety Guards** | Dangerous command patterns (e.g. `rm -rf /`, `sudo`, `mkfs`) are blocked |
| ⏱️ **Timeouts** | Shell commands (60s) and HTTP calls (120s) are capped to prevent hangs |
| 📜 **Context History** | Interactive mode keeps the last 40 messages for coherent conversations |
| 🎨 **Colored UI** | ANSI-styled terminal output for readability |
| 🔑 **`.env` Support** | API keys are loaded from a local `.env` file (anchored to script dir) |

---

## 📦 Installation

### Prerequisites
- **Termux** installed on your Android device ([download here](https://f-droid.org/en/packages/com.termux/))
- An **OpenRouter API key** ([get one free](https://openrouter.ai/keys))

### Steps

```bash
# 1. Clone or download the project
git clone https://github.com/your-username/mychatbot.git
cd mychatbot

# 2. Run the installer
chmod +x install.sh
./install.sh
```

The `install.sh` script will:
1. Update Termux packages
2. Install `python` and `git`
3. Upgrade `pip`
4. Install the `requests` library

---

## 🔧 Configuration

Create a `.env` file in the same directory as `tool.py`:

```bash
echo "OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxxxxxx" > .env
```

> ⚠️ **Important:** Your API key **must** start with `sk-or-`. The script will refuse to run otherwise.

Alternatively, export it directly:

```bash
export OPENROUTER_API_KEY='sk-or-v1-xxxxxxxxxxxxxxxxxxxx'
```

---

## 🚀 Usage

### One-Shot Mode

Run a single task and exit when done:

```bash
python tool.py "查看当前目录 git 状态"
```

```bash
python tool.py "list all .py files and show the first 20 lines of each"
```

### Interactive Mode

Start a persistent chat session:

```bash
python tool.py
```

Inside interactive mode:
- Type your task and press **Enter**
- Type `exit`, `quit`, or `:q` (or press **Ctrl-D**) to leave
- **Ctrl-C** cancels the current input line

---

## 🧠 How It Works

```
┌─────────────┐     ┌───────────────┐     ┌──────────────┐
│   You       │ ──▶ │  Mychatbot    │ ──▶ │ OpenRouter   │
│  (prompt)   │     │  (agent loop) │     │    API       │
└─────────────┘     └───────┬───────┘     └──────┬───────┘
                            │                    │
                            │  tool_calls ◀──────┘
                            ▼
                    ┌───────────────┐
                    │  run_shell    │
                    │  read_file    │
                    └───────┬───────┘
                            │ results
                            ▼
                    ┌───────────────┐
                    │  Final answer │
                    │  "DONE: ..."  │
                    └───────────────┘
```

1. Your task is sent to the model along with a **system prompt** and **tool definitions**.
2. The model responds with either a **final answer** or **tool calls**.
3. Mychatbot executes the tools locally and feeds the results back.
4. This loop continues until the model returns a text answer (usually prefixed with `DONE:`) or `MAX_STEPS` (15) is reached.

---

## 🛠️ Available Tools

### `run_shell`
Executes a shell command inside Termux.

```json
{
  "command": "git status"
}
```

**Returns:** exit code, stdout, and stderr (capped at 8000 chars).

### `read_file`
Reads the contents of a file.

```json
{
  "path": "README.md"
}
```

**Returns:** file contents (capped at 8000 chars).

---

## 🛡️ Safety & Limitations

- **Blocked patterns:** `rm -rf /`, `sudo`, `mkfs`, `> /dev/sda`, `dd if=`, fork bombs, `chmod -R 777 /`
- **Timeouts:** Shell `60s` • HTTP `120s`
- **Step limit:** 15 tool iterations per turn
- **Output truncation:** 8000 chars per tool result

> ⚠️ **Disclaimer:** This tool executes shell commands generated by an AI model. While safety guards exist, **you are responsible** for reviewing what runs on your device. Use at your own risk.

---

## ⚙️ Configuration Reference

All settings live at the top of `tool.py`:

| Variable | Default | Description |
|---|---|---|
| `MODEL` | `baidu/ernie-5.5-flash-preview:free` | OpenRouter model ID |
| `MAX_STEPS` | `15` | Agent loop cap per turn |
| `MAX_HISTORY` | `40` | Messages kept in interactive mode |
| `TIMEOUT_SHELL` | `60` | Shell command timeout (seconds) |
| `TIMEOUT_HTTP` | `120` | API request timeout (seconds) |
| `ENDPOINT` | `https://openrouter.ai/api/v1/chat/completions` | API base URL |

To use a different model, just edit `MODEL` — any OpenRouter-compatible model with tool support works.

---

## 📂 Project Structure

```
mychatbot/
├── tool.py        # Main agent script (CLI, tools, API calls)
├── install.sh     # Termux installer
├── .env           # Your API key (create this — do NOT commit)
└── README.md      # This file
```

---

## 🐛 Troubleshooting

| Problem | Solution |
|---|---|
| `OPENROUTER_API_KEY missing or invalid` | Ensure `.env` exists next to `tool.py` and the key starts with `sk-or-` |
| `HTTP 401` from OpenRouter | Key is invalid or expired — regenerate at openrouter.ai/keys |
| `HTTP 429` | Rate limit reached — wait, or use a different model |
| Commands hang | Check `TIMEOUT_SHELL` in `tool.py` |
| `ModuleNotFoundError: requests` | Run `pip install requests` |

---

## 🤝 Contributing

Contributions, issues, and feature requests are welcome!
1. Fork the repo
2. Create a branch (`git checkout -b feature/amazing`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push (`git push origin feature/amazing`)
5. Open a Pull Request

---

## 📜 License

Distributed under the **MIT License**. See `LICENSE` for details.

---

## 🙌 Acknowledgements

- [OpenRouter](https://openrouter.ai/) — unified API for LLMs
- [Termux](https://termux.dev/) — Linux environment for Android
- The open-source community for continuous inspiration

---

<div align="center">

**Built by [Mr JV SIBANYONI](https://github.com/your-username)**

⭐ If this project helped you, please give it a star! ⭐

</div>