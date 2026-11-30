#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="${PREFIX:-$HOME/.local}/bin"
mkdir -p "$TARGET_DIR"

cp "$HERE/music.py" "$HERE/song.py" "$HERE/downloader.py" "$HERE/shell.py" "$TARGET_DIR/"
chmod +x "$TARGET_DIR/music.py"

command -v termux-fix-shebang >/dev/null 2>&1 && \
  termux-fix-shebang "$TARGET_DIR/music.py"

cat > "$TARGET_DIR/music" <<'SH'
#!/usr/bin/env bash
exec python "$(dirname "$(readlink -f "$0")")/music.py" "$@"
SH
chmod +x "$TARGET_DIR/music"

if [ -n "${TERMUX_VERSION:-}" ]; then
  SHARE="$HOME/.termux/termux-url-opener"
  mkdir -p "$(dirname "$SHARE")"
  [ -f "$SHARE" ] || {
    printf '#!/usr/bin/env bash\nmusic song "$1"\n' > "$SHARE"
    chmod +x "$SHARE"
    echo "✔ installed share handler"
  }
fi

echo "✔ installed music → $TARGET_DIR/music"
echo "  run:  music doctor"