"""TYPE BEAT VIDEO MAKER – Startpunkt.

Zum Starten:  python main.py
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox

from core.beat_info import create_youtube_file, get_beat_name
from core.ffmpeg_tools import find_ffmpeg, get_media_duration
from core.media_creator import (
    create_normal_video,
    create_short_from_mkv,
    create_short_mp3,
)
from core.time_utils import format_time, parse_time


# ============================================================
# EINGABEN
# ============================================================

def pick_file(title, filetypes):
    return filedialog.askopenfilename(title=title, filetypes=filetypes)


def ask_start_time(audio_duration):
    while True:
        start_input = input("\nShort MP3 start (min:second): ")

        try:
            start_time = parse_time(start_input)

            if start_time < 0:
                raise ValueError("Start time cannot be negative.")

            if start_time >= audio_duration:
                raise ValueError("Start time must be before the end of the beat.")

            return start_time

        except ValueError as error:
            print(f"Invalid time: {error}")


def ask_end_time(start_time, audio_duration):
    while True:
        end_input = input("Short MP3 end (min:second): ")

        try:
            end_time = parse_time(end_input)

            if end_time <= start_time:
                raise ValueError("End time must be after the start time.")

            if end_time > audio_duration:
                raise ValueError("End time cannot be after the end of the beat.")

            return end_time

        except ValueError as error:
            print(f"Invalid time: {error}")


# ============================================================
# ABSCHLUSS-ANZEIGE
# ============================================================

def show_summary(output_folder, normal_output, short_mp3_output,
                 short_video_output, youtube_file):
    has_short_video = os.path.isfile(short_video_output)

    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)

    print(f"\nFolder:\n{output_folder}")
    print(f"\nNormal video:\n{normal_output}")
    print(f"\nShort MP3:\n{short_mp3_output}")

    if has_short_video:
        print(f"\nShort video:\n{short_video_output}")

    print(f"\nYouTube text:\n{youtube_file}")

    text = (
        "Everything has been created.\n\n"
        f"Folder:\n{output_folder}\n\n"
        f"Normal video:\n{os.path.basename(normal_output)}\n\n"
        f"Short MP3:\n{os.path.basename(short_mp3_output)}"
    )

    if has_short_video:
        text += (
            "\n\nShort video:\n"
            f"{os.path.basename(short_video_output)}\n\n"
            "The Short video contains NO audio.\n\n"
            "Add the Short MP3 separately in DaVinci Resolve."
        )

    messagebox.showinfo("Finished", text)


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 60)
    print("TYPE BEAT VIDEO MAKER")
    print("=" * 60)

    # --- FFmpeg finden ---------------------------------------

    ffmpeg, ffprobe = find_ffmpeg()

    if ffmpeg is None:
        messagebox.showerror(
            "FFmpeg not found",
            "FFmpeg was not found.\n\n"
            "Put ffmpeg.exe and ffprobe.exe "
            "in the same folder as this Python script.",
        )
        return

    print(f"\nFFmpeg:\n{ffmpeg}")
    print(f"\nFFprobe:\n{ffprobe}")

    # --- Datei-Dialoge vorbereiten ---------------------------

    root = tk.Tk()
    root.withdraw()

    print("\nSelect your beat...")
    audio_file = pick_file(
        "Select your type beat",
        [
            ("Audio files", "*.mp3 *.wav *.m4a *.flac"),
            ("MP3 files", "*.mp3"),
            ("All files", "*.*"),
        ],
    )
    if not audio_file:
        return

    print("\nSelect your artwork...")
    image_file = pick_file(
        "Select your artwork",
        [
            ("Image files", "*.jpg *.jpeg *.png *.webp"),
            ("JPG files", "*.jpg *.jpeg"),
            ("PNG files", "*.png"),
            ("All files", "*.*"),
        ],
    )
    if not image_file:
        return

    # --- Beat-Name & Länge -----------------------------------

    try:
        beat_name = get_beat_name(audio_file)
    except ValueError as error:
        messagebox.showerror("Filename Error", str(error))
        return

    print(f"\nBeat name:\n{beat_name}")

    try:
        audio_duration = get_media_duration(ffprobe, audio_file)
    except Exception as error:
        messagebox.showerror("Audio Error", str(error))
        return

    print(f"\nBeat length: {format_time(audio_duration)}")

    # --- Short-MP3 Start / Ende ------------------------------

    start_time = ask_start_time(audio_duration)
    end_time = ask_end_time(start_time, audio_duration)

    print(f"\nShort MP3 duration: {format_time(end_time - start_time)}")

    # --- Ausgabeordner & Dateinamen --------------------------

    output_folder = os.path.join(os.path.dirname(audio_file), beat_name)
    os.makedirs(output_folder, exist_ok=True)

    print(f"\nOutput folder:\n{output_folder}")

    normal_output = os.path.join(output_folder, f"{beat_name}_TYPE_BEAT.mp4")
    short_mp3_output = os.path.join(output_folder, f"{beat_name}_SHORT.mp3")
    short_video_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO.mp4")

    # --- YOUTUBE.txt -----------------------------------------

    try:
        youtube_file = create_youtube_file(output_folder, beat_name)
    except Exception as error:
        messagebox.showerror("YOUTUBE.txt Error", str(error))
        return

    # --- Normales Video --------------------------------------

    try:
        create_normal_video(ffmpeg, image_file, audio_file, normal_output)
    except Exception as error:
        messagebox.showerror("Normal Video Error", str(error))
        return

    # --- Short MP3 -------------------------------------------

    try:
        create_short_mp3(ffmpeg, audio_file, short_mp3_output, start_time, end_time)
    except Exception as error:
        messagebox.showerror("Short MP3 Error", str(error))
        return

    # --- Short Video aus MKV (optional) ----------------------

    print("\nSelect your MKV...")
    mkv_file = pick_file(
        "Select MKV for Short",
        [
            ("MKV video", "*.mkv"),
            ("Video files", "*.mkv *.mp4 *.mov *.webm"),
            ("All files", "*.*"),
        ],
    )

    if mkv_file:
        try:
            create_short_from_mkv(ffmpeg, ffprobe, mkv_file, short_video_output)
        except Exception as error:
            messagebox.showerror("Short Video Error", str(error))
            return
    else:
        print("\nNo MKV selected.")
        print("Only the Short MP3 will be created.")

    # --- Fertig ----------------------------------------------

    show_summary(
        output_folder, normal_output, short_mp3_output,
        short_video_output, youtube_file,
    )


if __name__ == "__main__":
    main()