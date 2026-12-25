#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
VENV_DIR="$SCRIPT_DIR/.venv"

if [ ! -x "$VENV_DIR/bin/python" ]; then
  python3 -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$SCRIPT_DIR/requirements.txt"

if ! command -v tesseract >/dev/null 2>&1; then
  echo "Error: Tesseract OCR is not installed." >&2
  echo "Install it on macOS with: brew install tesseract" >&2
  exit 1
fi

exec "$VENV_DIR/bin/python" -m photo_archive.cli "$@"
