"""TYPE BEAT VIDEO MAKER - entry point.

Start with:  python main.py

Everything happens in one window (core/app_window.py): ALL inputs are
collected first, then everything runs without further interaction.
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Optional

from core.auto_beat_info import detect_beat_info
from core.beat_info import find_shorts_file, get_beat_info
from core.config import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from core.ffmpeg_tools import find_ffmpeg, get_media_duration
from core.file_finder import dialog_filetypes, select_file
from core.render_job import Inputs
from core.settings_dialog import ask_settings
from core.time_utils import format_time


# ============================================================
# HELPERS
# ============================================================

def report_cancel(reason: str) -> None:
    """Report a cancellation in the console and in a dialog."""
    print(f"\nCancelled: {reason}")

    messagebox.showinfo(
        "Cancelled",
        f"Cancelled: {reason}\n\nNothing was created.",
    )


# ============================================================
# COLLECT ALL INPUTS
# ============================================================

def collect_inputs(root: tk.Tk, ffmpeg: str, ffprobe: str) -> Optional[Inputs]:
    """Ask for everything up front.

    Returns None if the user cancelled or an input cannot be used (the
    reason has already been shown).
    """
    # --- Beat ------------------------------------------------

    print("\nSelect your beat...")
    audio_file = filedialog.askopenfilename(
        title="Select your type beat",
        filetypes=dialog_filetypes("Audio files", AUDIO_EXTENSIONS),
    )
    if not audio_file:
        report_cancel("No beat selected.")
        return None

    try:
        beat_name, bpm, key = get_beat_info(audio_file)
    except ValueError as error:
        # No BPM and key in the file name: read them from the file tags or
        # estimate them from the audio, and let the user confirm (core/auto_beat_info.py)
        info, reason = detect_beat_info(
            root, ffmpeg, audio_file, error, ffprobe
        )

        if info is None:
            if reason:
                report_cancel(reason)
            return None

        beat_name, bpm, key = info

    print(f"\nBeat name: {beat_name}")
    print(f"BPM: {bpm}")
    print(f"Key: {key}")

    try:
        audio_duration = get_media_duration(ffprobe, audio_file)
    except Exception as error:
        messagebox.showerror("Audio Error", str(error))
        return None

    print(f"Beat length: {format_time(audio_duration)}")

    # The beat's folder is searched for artwork, video and shorts.txt
    beat_folder = os.path.dirname(audio_file)

    # --- Artwork ---------------------------------------------

    image_file = select_file(
        root, ffmpeg, ffprobe, "image", beat_folder, beat_name,
        IMAGE_EXTENSIONS, "Select your artwork", "Image files",
    )
    if not image_file:
        report_cancel("No artwork selected.")
        return None

    print(f"Artwork: {image_file}")

    # --- Video for the Short (optional) ----------------------

    mkv_file = select_file(
        root, ffmpeg, ffprobe, "video", beat_folder, beat_name,
        VIDEO_EXTENSIONS,
        "Select video for Short  (Cancel = no Short video)",
        "Video files",
        allow_skip=True,
    )

    if mkv_file:
        print(f"Video: {mkv_file}")
    else:
        print("No video selected. Only the Short MP3 will be created.")

    # --- shorts.txt (only prompts if it is not found) --------

    try:
        shorts_file = find_shorts_file(beat_folder)
    except FileNotFoundError:
        report_cancel("No shorts.txt selected.")
        return None

    # --- Bars + crop position --------------------------------

    settings = ask_settings(
        root, ffmpeg, ffprobe,
        beat_name, bpm, key,
        audio_duration, mkv_file,
    )

    if settings is None:
        report_cancel("The settings window was closed.")
        return None

    start_time = settings["start_time"]
    end_time = settings["end_time"]

    print(
        f"\nShort MP3: bar {settings['start_bar']:g} -> "
        f"bar {settings['end_bar']:g}  "
        f"({format_time(start_time)} -> {format_time(end_time)}, "
        f"{format_time(end_time - start_time)})"
    )

    if mkv_file:
        print(f"Crop position: {settings['crop_position']}")

    return Inputs(
        audio_file, beat_name, bpm, image_file, mkv_file, shorts_file, settings
    )


# ============================================================
# MAIN
# ============================================================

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
