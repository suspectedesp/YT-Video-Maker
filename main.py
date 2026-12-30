"""TYPE BEAT VIDEO MAKER - entry point.

Start with:  python main.py

Everything happens in one window (core/app_window.py): ALL inputs are
collected first, then everything runs without further interaction.
"""

import sys
import tkinter as tk
import traceback
from tkinter import messagebox
from typing import Optional

from core.ffmpeg_tools import find_ffmpeg
from core.log_file import start_log


def show_startup_error(title: str, message: str) -> None:
    # Without a root window tkinter would open an empty one
    root = tk.Tk()
    root.withdraw()

    messagebox.showerror(title, message)


def main() -> None:
    print("=" * 60)
    print("TYPE BEAT VIDEO MAKER")
    print("=" * 60)

    ffmpeg, ffprobe = find_ffmpeg()

    if ffmpeg is None:
        show_startup_error(
            "FFmpeg not found",
            "FFmpeg was not found.\n\n"
            "Put ffmpeg and ffprobe in the same folder as main.py, "
            "or install them so that they are in your PATH.",
        )
        return

    print(f"\nFFmpeg:\n{ffmpeg}")
    print(f"\nFFprobe:\n{ffprobe}")

    try:
        # Here, so that a missing package leads to a message
        from core.app_window import run
    except ImportError as error:
        show_startup_error(
            "Setup needed",
            f"A Python package is missing ({error}).\n\n"
            "Run setup.bat (Windows) or ./setup.sh (Linux/macOS) once, "
            "then start the program again.",
        )
        return

    run(ffmpeg, ffprobe)


def show_crash(error: Exception, log_file: Optional[str]) -> None:
    message = f"The program has stopped because of an error:\n\n{error!r}"

    if log_file is not None:
        message += f"\n\nDetails are in the log file:\n{log_file}"

    show_startup_error("Unexpected Error", message)


def start() -> int:
    """Run the program and return its exit code."""
    log_file = start_log()

    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C. Files that were already created "
              "stay in the output folder.")
    except Exception as error:
        traceback.print_exc()
        show_crash(error, log_file)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(start())
