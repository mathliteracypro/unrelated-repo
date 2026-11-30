#!/data/data/com.termux/files/usr/bin/bash
set -e

PROJECT_DIR="$HOME/MyProjects/assistance"
VENV_DIR="$PROJECT_DIR/venv"

echo "=== 1. Update Termux ==="
pkg update -y && pkg upgrade -y

echo "=== 2. Install Python + git ==="
pkg install -y python git

echo "=== 3. Create venv inside assistance/ ==="
if [ ! -d "$VENV_DIR" ]; then
    python -m venv "$VENV_DIR"
fi

echo "=== 4. Upgrade pip inside venv ==="
"$VENV_DIR/bin/python" -m pip install --upgrade pip

echo "=== 5. Install deps into venv ==="
"$VENV_DIR/bin/pip" install requests

echo ""
echo "=== ✅ Done ==="
echo ""
echo "Activate:"
echo "  source $VENV_DIR/bin/activate"
echo ""
echo "Run:"
echo "  cd $PROJECT_DIR && python tool.py 'list files in the current directory'"
