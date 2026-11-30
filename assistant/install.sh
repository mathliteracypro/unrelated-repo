#!/data/data/com.termux/files/usr/bin/bash
set -e

echo "=== 1. Update Termux ==="
pkg update -y && pkg upgrade -y

echo "=== 2. Install Python + git ==="
pkg install -y python git

echo "=== 3. Upgrade pip ==="
python -m ensurepip --upgrade
pip install --upgrade pip

echo "=== 4. Install pure-Python deps only ==="
pip install requests

echo ""
echo "=== ✅ Done ==="
echo ""
echo "Next:"
echo "  export OPENROUTER_API_KEY='sk-or-v1-xxxxx'"
echo "  python tool.py '查看当前目录 git 状态'"