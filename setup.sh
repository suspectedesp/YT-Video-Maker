#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

fail() {
    echo
    echo "FAILED: $1"
    shift

    for line in "$@"; do
        echo "$line"
    done

    exit 1
} >&2

is_supported() {
    "$1" -c "import sys; sys.exit(sys.version_info < (3, 8))" >/dev/null 2>&1
}

echo "============================================================"
echo "YT-VIDEO-MAKER  -  Setup"
echo "============================================================"
echo

# --- Python 3.8 or newer --------------------------------------

echo "[1/5] Looking for Python 3.8 or newer..."

python=""

for candidate in python3 python; do
    if is_supported "$candidate"; then
        python="$candidate"
        break
    fi
done

if [ -z "$python" ]; then
    fail "Python 3.8 or newer was not found." \
        "Debian/Ubuntu:  sudo apt install python3" \
        "macOS:          brew install python"
fi

"$python" --version

# --- Tkinter --------------------------------------------------

echo
echo "[2/5] Checking Tkinter..."

if ! "$python" -c "import tkinter"; then
    fail "Tkinter is missing in this Python installation." \
        "Debian/Ubuntu:  sudo apt install python3-tk" \
        "macOS:          brew install python-tk"
fi

# --- Virtual environment --------------------------------------

echo
echo "[3/5] Preparing the virtual environment..."

if [ -x ".venv/bin/python" ]; then
    echo "Using the existing .venv folder."
elif ! "$python" -m venv .venv; then
    fail "The virtual environment could not be created." \
        "Debian/Ubuntu:  sudo apt install python3-venv" \
        "Then delete the .venv folder and run setup again."
fi

if ! is_supported ".venv/bin/python"; then
    fail "The Python in the .venv folder does not work or is too old." \
        "Delete the .venv folder and run setup again."
fi

# --- Packages -------------------------------------------------

echo
echo "[4/5] Installing the Python packages..."

if ! .venv/bin/python -m pip install -r requirements.txt; then
    fail "The Python packages could not be installed." \
        "Check your internet connection. If pip is missing, delete the .venv" \
        "folder and run setup again (Debian/Ubuntu: sudo apt install python3-venv)."
fi

# --- FFmpeg ---------------------------------------------------

echo
echo "[5/5] Looking for FFmpeg and FFprobe..."

if { [ -f ffmpeg ] && [ -f ffprobe ]; } \
    || { [ -f core/ffmpeg ] && [ -f core/ffprobe ]; } \
    || { command -v ffmpeg && command -v ffprobe; } >/dev/null; then
    echo "Found."
else
    echo
    echo "WARNING: FFmpeg and FFprobe were not found. The program needs both."
    echo "Install them with:"
    echo "    Debian/Ubuntu:  sudo apt install ffmpeg"
    echo "    macOS:          brew install ffmpeg"
fi

echo
echo "============================================================"
echo "Setup finished. Start the program with ./run.sh"
echo "============================================================"
