"""TYPE BEAT VIDEO MAKER - entry point.

Start with:  python main.py

Everything happens in one window (core/app_window.py): ALL inputs are
collected first, then everything runs without further interaction.
"""

import tkinter as tk
from tkinter import messagebox

from core.ffmpeg_tools import find_ffmpeg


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


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C. Files that were already created "
              "stay in the output folder.")
