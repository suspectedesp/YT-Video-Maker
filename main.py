"""TYPE BEAT VIDEO MAKER – Startpunkt.

Zum Starten:  python main.py

Ablauf: Zuerst werden ALLE Angaben abgefragt (Beat, Artwork, MKV,
Start-/End-Bar, Crop-Position), danach läuft alles ohne Eingriff durch.
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from core.audio_sync import find_alignment, plan_synced_cut
from core.beat_info import create_youtube_file, find_shorts_file, get_beat_info
from core.ffmpeg_tools import find_ffmpeg, get_media_duration
from core.media_creator import (
    create_normal_video,
    create_short_from_mkv,
    create_short_mp3,
    create_synced_short,
)
from core.settings_dialog import ask_settings
from core.time_utils import format_time


# ============================================================
# HILFSFUNKTIONEN
# ============================================================

def pick_file(title, filetypes):
    return filedialog.askopenfilename(title=title, filetypes=filetypes)


def report_cancel(reason):
    """Meldet einen Abbruch in der Konsole und per Fenster."""
    print(f"\nCancelled: {reason}")

    messagebox.showinfo(
        "Cancelled",
        f"Cancelled: {reason}\n\nNothing was created.",
    )


def open_folder(path):
    """Öffnet den Ordner im Datei-Explorer."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])
    except Exception as error:
        print(f"Could not open the folder: {error}")


def try_synced_short(ffmpeg, ffprobe, mkv_file, audio_file, output_file,
                     settings):
    """Versucht, das Short-Video automatisch zum Beat auszurichten.

    Gibt (erfolgreich, nachricht) zurück. Klappt etwas nicht, ist das kein
    Fehler: Es bleibt einfach bei "wie gehabt" (Video ohne Ton, du richtest
    es selbst in DaVinci aus).
    """
    print("\nChecking if the MKV audio can be aligned with the beat...")

    start_time = settings["start_time"]
    end_time = settings["end_time"]

    try:
        offset, message = find_alignment(ffmpeg, ffprobe, mkv_file, audio_file)

        if offset is None:
            return False, message

        mkv_duration = get_media_duration(ffprobe, mkv_file)

        video_start, problem = plan_synced_cut(
            offset, start_time, end_time, mkv_duration
        )

        if video_start is None:
            return False, problem

        print(message)
        print(f"MKV starts at beat time {format_time(max(offset, 0))}"
              if offset >= 0 else
              f"Beat starts {format_time(-offset)} into the MKV")

        create_synced_short(
            ffmpeg, ffprobe, mkv_file, audio_file, output_file,
            video_start, start_time, end_time - start_time,
            settings["crop_position"],
        )

        return True, message

    except Exception as error:
        return False, f"Automatic alignment failed: {error}"


def show_summary(output_folder, normal_output, short_mp3_output,
                 short_video_output, youtube_file, settings,
                 synced_output, sync_message):
    has_short_video = os.path.isfile(short_video_output)
    has_synced = os.path.isfile(synced_output)

    bars_text = (
        f"bar {settings['start_bar']:g} -> bar {settings['end_bar']:g}"
    )

    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)

    print(f"\nFolder:\n{output_folder}")
    print(f"\nNormal video:\n{normal_output}")
    print(f"\nShort MP3 ({bars_text}):\n{short_mp3_output}")

    if has_short_video:
        print(f"\nShort video:\n{short_video_output}")

    if has_synced:
        print(f"\nSynced Short video (with audio):\n{synced_output}")
    elif sync_message:
        print(f"\nAuto-align: not possible - {sync_message}")

    print(f"\nYouTube text:\n{youtube_file}")

    text = (
        "Everything has been created.\n\n"
        f"Folder:\n{output_folder}\n\n"
        f"Normal video:\n{os.path.basename(normal_output)}\n\n"
        f"Short MP3 ({bars_text}):\n{os.path.basename(short_mp3_output)}"
    )

    if has_short_video:
        text += (
            "\n\nShort video:\n"
            f"{os.path.basename(short_video_output)}\n\n"
            "The Short video contains NO audio.\n\n"
            "Add the Short MP3 separately in DaVinci Resolve."
        )

    if has_synced:
        text += (
            "\n\nAutomatically aligned:\n"
            f"{os.path.basename(synced_output)}\n\n"
            "This one is already cut to the selected bars and has the "
            "beat audio. Please check it once before you upload it."
        )
    elif sync_message:
        text += (
            "\n\nAuto-align was not possible:\n"
            f"{sync_message}\n\n"
            "Align the Short video and the Short MP3 yourself in DaVinci "
            "Resolve."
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

    root = tk.Tk()
    root.withdraw()

    # ========================================================
    # ALLE ANGABEN ABFRAGEN
    # ========================================================

    # --- Beat ------------------------------------------------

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
        report_cancel("No beat selected.")
        return

    try:
        beat_name, bpm, key = get_beat_info(audio_file)
    except ValueError as error:
        messagebox.showerror("Filename Error", str(error))
        return

    print(f"\nBeat name: {beat_name}")
    print(f"BPM: {bpm}")
    print(f"Key: {key}")

    try:
        audio_duration = get_media_duration(ffprobe, audio_file)
    except Exception as error:
        messagebox.showerror("Audio Error", str(error))
        return

    print(f"Beat length: {format_time(audio_duration)}")

    # --- Artwork ---------------------------------------------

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
        report_cancel("No artwork selected.")
        return

    # --- MKV (optional) --------------------------------------

    print("\nSelect your MKV...")
    mkv_file = pick_file(
        "Select MKV for Short  (Cancel = no Short video)",
        [
            ("MKV video", "*.mkv"),
            ("Video files", "*.mkv *.mp4 *.mov *.webm"),
            ("All files", "*.*"),
        ],
    )

    if not mkv_file:
        print("No MKV selected. Only the Short MP3 will be created.")

    # --- shorts.txt (nur Nachfrage, falls nicht neben dem Skript) ---

    try:
        shorts_file = find_shorts_file()
    except FileNotFoundError:
        report_cancel("No shorts.txt selected.")
        return

    # --- Bars + Crop-Position --------------------------------

    settings = ask_settings(
        root, ffmpeg, ffprobe,
        beat_name, bpm, key,
        audio_duration, mkv_file,
    )

    if settings is None:
        report_cancel("The settings window was closed.")
        return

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

    # ========================================================
    # AB HIER LÄUFT ALLES AUTOMATISCH
    # ========================================================

    # --- Ausgabeordner & Dateinamen --------------------------

    output_folder = os.path.join(os.path.dirname(audio_file), beat_name)
    os.makedirs(output_folder, exist_ok=True)

    print(f"\nOutput folder:\n{output_folder}")

    normal_output = os.path.join(output_folder, f"{beat_name}_TYPE_BEAT.mp4")
    short_mp3_output = os.path.join(output_folder, f"{beat_name}_SHORT.mp3")
    short_video_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO.mp4")
    synced_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO_SYNCED.mp4")

    # --- YOUTUBE.txt -----------------------------------------

    try:
        youtube_file = create_youtube_file(shorts_file, output_folder, beat_name)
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

    # --- Short Video aus MKV ---------------------------------

    if mkv_file:
        try:
            create_short_from_mkv(
                ffmpeg, ffprobe, mkv_file, short_video_output,
                settings["crop_position"],
            )
        except Exception as error:
            messagebox.showerror("Short Video Error", str(error))
            return

    # --- Automatisch ausrichten (nur wenn im MKV der Beat zu hören ist) ---

    sync_message = None

    if mkv_file:
        synced, sync_message = try_synced_short(
            ffmpeg, ffprobe, mkv_file, audio_file, synced_output, settings
        )

        if synced:
            sync_message = None
        else:
            print(f"\nAuto-align skipped: {sync_message}")

    # --- Fertig ----------------------------------------------

    open_folder(output_folder)

    show_summary(
        output_folder, normal_output, short_mp3_output,
        short_video_output, youtube_file, settings,
        synced_output, sync_message,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C. Files that were already created "
              "stay in the output folder.")