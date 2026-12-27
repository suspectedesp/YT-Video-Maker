"""TYPE BEAT VIDEO MAKER - entry point.

Start with:  python main.py

Flow: ALL inputs are collected first (beat, artwork, MKV, start/end bar,
crop position), then everything runs without further interaction.
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from core.audio_sync import choose_cuts, find_alignment
from core.auto_beat_info import detect_beat_info
from core.beat_info import create_youtube_file, find_shorts_file, get_beat_info
from core.config import (
    ALWAYS_CREATE_FULL_SHORT,
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    SHOW_TIMING,
    VIDEO_EXTENSIONS,
)
from core.ffmpeg_tools import find_ffmpeg, get_media_duration
from core.file_finder import dialog_filetypes, select_file
from core.media_creator import (
    create_normal_video,
    create_short_from_mkv,
    create_short_mp3,
    create_synced_short,
    create_thumbnail,
)
from core.settings_dialog import ask_settings
from core.time_utils import StepTimer, format_time, seconds_to_bar


# ============================================================
# HELPERS
# ============================================================

def pick_file(title, filetypes):
    return filedialog.askopenfilename(title=title, filetypes=filetypes)


def report_cancel(reason):
    """Report a cancellation in the console and in a dialog."""
    print(f"\nCancelled: {reason}")

    messagebox.showinfo(
        "Cancelled",
        f"Cancelled: {reason}\n\nNothing was created.",
    )


def open_folder(path):
    """Open the folder in the file explorer."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])
    except Exception as error:
        print(f"Could not open the folder: {error}")


def describe_offset(offset, bpm):
    """Short description of where in the beat the recording starts."""
    if offset >= 0:
        return f"the recording starts at bar {seconds_to_bar(offset, bpm):.1f} of the beat"

    return f"the beat starts {-offset:.1f}s into the recording"


def alt_path(output_file, number):
    base, extension = os.path.splitext(output_file)

    return f"{base}_ALT{number}{extension}"


def try_synced_short(ffmpeg, ffprobe, mkv_file, audio_file, output_file,
                     settings, bpm, timer):
    """Try to align the short video with the beat automatically.

    Returns (files, note, problem):
      files:   list of (path, offset, video_start), most likely first
      note:    text if the beat repeats and there are several variants
      problem: reason if nothing was created

    Failure is not an error: it just falls back to the manual workflow
    (video without audio, aligned by hand in DaVinci).
    """
    print("\nChecking if the MKV audio can be aligned with the beat...")

    start_time = settings["start_time"]
    end_time = settings["end_time"]

    try:
        with timer.step("Auto-align: audio analysis"):
            offsets, message = find_alignment(
                ffmpeg, ffprobe, mkv_file, audio_file
            )

        if not offsets:
            return [], None, message

        print(message)

        mkv_duration = get_media_duration(ffprobe, mkv_file)

        cuts, problem = choose_cuts(offsets, start_time, end_time, mkv_duration)

        if not cuts:
            return [], None, problem

        files = []

        for index, (offset, video_start) in enumerate(cuts):
            path = output_file if index == 0 else alt_path(output_file, index)

            print(f"\nVariant {index + 1}: {describe_offset(offset, bpm)}")

            label = (
                "Aligned Short video"
                if len(cuts) == 1
                else f"Aligned Short video (variant {index + 1})"
            )

            with timer.step(label):
                create_synced_short(
                    ffmpeg, ffprobe, mkv_file, audio_file, path,
                    video_start, start_time, end_time - start_time,
                    settings["crop_position"],
                )

            files.append((path, offset, video_start))

        note = None

        if len(offsets) > 1:
            lines = [
                "Your beat repeats (loop), so the audio fits at several "
                "places and the sound alone cannot tell which part of the "
                "recording belongs to your bars."
            ]

            for index, (path, offset, _) in enumerate(files):
                label = "Best guess" if index == 0 else f"Alternative {index}"

                lines.append(
                    f"{label} ({os.path.basename(path)}): "
                    f"{describe_offset(offset, bpm)}."
                )

            if len(files) > 1:
                lines.append(
                    "Check the picture. If it is the wrong part of the "
                    "recording, use one of the alternatives."
                )
            else:
                lines.append(
                    "Only this position fits the selected bars."
                )

            note = "\n".join(lines)

        return files, note, None

    except Exception as error:
        return [], None, f"Automatic alignment failed: {error}"


def show_summary(output_folder, normal_output, short_mp3_output,
                 short_video_output, has_short_video, youtube_file,
                 thumbnail_output, settings, synced_files, sync_note,
                 sync_problem, timer, youtube_warnings):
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

    for path, _, _ in synced_files:
        print(f"\nSynced Short video (with audio):\n{path}")

    if sync_note:
        print(f"\n{sync_note}")

    if sync_problem:
        print(f"\nAuto-align: not possible - {sync_problem}")

    print(f"\nYouTube text:\n{youtube_file}")

    warning_text = ""

    if youtube_warnings:
        warning_text = (
            "ATTENTION - YouTube limits (YOUTUBE.txt):\n"
            + "\n".join(f"- {warning}" for warning in youtube_warnings)
            + "\n\n"
        )

        print(f"\n{warning_text.rstrip()}")

    print(f"\nThumbnail:\n{thumbnail_output}")

    if SHOW_TIMING:
        print(f"\nTime per step:\n{timer.summary()}")

    text = (
        "Everything has been created.\n\n"
        + warning_text
        + f"Folder:\n{output_folder}\n\n"
        f"Normal video:\n{os.path.basename(normal_output)}\n\n"
        f"Thumbnail:\n{os.path.basename(thumbnail_output)}\n\n"
        f"Short MP3 ({bars_text}):\n{os.path.basename(short_mp3_output)}"
    )

    if has_short_video:
        text += (
            "\n\nShort video:\n"
            f"{os.path.basename(short_video_output)}\n\n"
            "The Short video contains NO audio.\n\n"
            "Add the Short MP3 separately in DaVinci Resolve."
        )

    if synced_files:
        text += (
            "\n\nAutomatically aligned:\n"
            f"{os.path.basename(synced_files[0][0])}\n\n"
            "This one is already cut to the selected bars and has the "
            "beat audio. Please check it once before you upload it."
        )

        if sync_note:
            text += f"\n\n{sync_note}"

    elif sync_problem:
        text += (
            "\n\nAuto-align was not possible:\n"
            f"{sync_problem}\n\n"
            "Align the Short video and the Short MP3 yourself in DaVinci "
            "Resolve."
        )

    if SHOW_TIMING:
        text += f"\n\nTime per step:\n{timer.summary()}"

    messagebox.showinfo("Finished", text)


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 60)
    print("TYPE BEAT VIDEO MAKER")
    print("=" * 60)

    # Before the first message box: without a root window tkinter would open
    # an empty one.
    root = tk.Tk()
    root.withdraw()

    # --- Locate FFmpeg ---------------------------------------

    ffmpeg, ffprobe = find_ffmpeg()

    if ffmpeg is None:
        messagebox.showerror(
            "FFmpeg not found",
            "FFmpeg was not found.\n\n"
            "Put ffmpeg and ffprobe in the same folder as main.py, "
            "or install them so that they are in your PATH.",
        )
        return

    print(f"\nFFmpeg:\n{ffmpeg}")
    print(f"\nFFprobe:\n{ffprobe}")

    # ========================================================
    # COLLECT ALL INPUTS
    # ========================================================

    # --- Beat ------------------------------------------------

    print("\nSelect your beat...")
    audio_file = pick_file(
        "Select your type beat",
        dialog_filetypes("Audio files", AUDIO_EXTENSIONS),
    )
    if not audio_file:
        report_cancel("No beat selected.")
        return

    try:
        beat_name, bpm, key = get_beat_info(audio_file)
    except ValueError as error:
        # No BPM and key in the file name: estimate them from the audio
        # and let the user confirm (core/auto_beat_info.py)
        info, reason = detect_beat_info(root, ffmpeg, audio_file, error)

        if info is None:
            if reason:
                report_cancel(reason)
            return

        beat_name, bpm, key = info

    print(f"\nBeat name: {beat_name}")
    print(f"BPM: {bpm}")
    print(f"Key: {key}")

    try:
        audio_duration = get_media_duration(ffprobe, audio_file)
    except Exception as error:
        messagebox.showerror("Audio Error", str(error))
        return

    print(f"Beat length: {format_time(audio_duration)}")

    # The beat's folder is searched for artwork and video
    beat_folder = os.path.dirname(audio_file)

    # --- Artwork ---------------------------------------------

    image_file = select_file(
        root, ffmpeg, ffprobe, "image", beat_folder, beat_name,
        IMAGE_EXTENSIONS, "Select your artwork", "Image files",
    )
    if not image_file:
        report_cancel("No artwork selected.")
        return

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

    # --- shorts.txt (only prompts if it is not found) ---

    try:
        shorts_file = find_shorts_file(beat_folder)
    except FileNotFoundError:
        report_cancel("No shorts.txt selected.")
        return

    # --- Bars + crop position --------------------------------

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
    # FROM HERE ON EVERYTHING RUNS AUTOMATICALLY
    # ========================================================

    # --- Output folder & file names --------------------------

    output_folder = os.path.join(os.path.dirname(audio_file), beat_name)
    os.makedirs(output_folder, exist_ok=True)

    print(f"\nOutput folder:\n{output_folder}")

    normal_output = os.path.join(output_folder, f"{beat_name}_TYPE_BEAT.mp4")
    short_mp3_output = os.path.join(output_folder, f"{beat_name}_SHORT.mp3")
    short_video_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO.mp4")
    synced_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO_SYNCED.mp4")
    thumbnail_output = os.path.join(output_folder, f"{beat_name}_THUMBNAIL.jpg")

    # Time measurement starts here, after all inputs have been given
    timer = StepTimer()

    # --- YOUTUBE.txt -----------------------------------------

    try:
        with timer.step("YOUTUBE.txt"):
            youtube_file, youtube_warnings = create_youtube_file(
                shorts_file, output_folder, beat_name
            )
    except Exception as error:
        messagebox.showerror("YOUTUBE.txt Error", str(error))
        return

    # --- Thumbnail -------------------------------------------

    try:
        with timer.step("Thumbnail"):
            create_thumbnail(ffmpeg, image_file, thumbnail_output)
    except Exception as error:
        messagebox.showerror("Thumbnail Error", str(error))
        return

    # --- Normal video ----------------------------------------

    try:
        with timer.step("Normal video"):
            create_normal_video(ffmpeg, image_file, audio_file, normal_output)
    except Exception as error:
        messagebox.showerror("Normal Video Error", str(error))
        return

    # --- Short MP3 -------------------------------------------

    try:
        with timer.step("Short MP3"):
            create_short_mp3(
                ffmpeg, audio_file, short_mp3_output, start_time, end_time
            )
    except Exception as error:
        messagebox.showerror("Short MP3 Error", str(error))
        return

    # --- Auto-align first (only if the beat is audible in the MKV) ---

    synced_files = []
    sync_note = None
    sync_problem = None

    if mkv_file:
        synced_files, sync_note, sync_problem = try_synced_short(
            ffmpeg, ffprobe, mkv_file, audio_file, synced_output, settings,
            bpm, timer,
        )

        if sync_problem:
            print(f"\nAuto-align skipped: {sync_problem}")

    # --- Full-length Short without audio ---------------------
    # Only needed if the alignment didn't work (manual alignment in
    # DaVinci), or if ALWAYS_CREATE_FULL_SHORT is on in config.py.

    has_short_video = False

    if mkv_file:
        if synced_files and not ALWAYS_CREATE_FULL_SHORT:
            print(
                "\nFull-length Short without audio skipped: the aligned "
                "Short replaces it (ALWAYS_CREATE_FULL_SHORT in config.py)."
            )
        else:
            try:
                with timer.step("Short video (full length, no audio)"):
                    create_short_from_mkv(
                        ffmpeg, ffprobe, mkv_file, short_video_output,
                        settings["crop_position"],
                    )

                has_short_video = True
            except Exception as error:
                messagebox.showerror("Short Video Error", str(error))
                return

    # --- Done ------------------------------------------------

    open_folder(output_folder)

    show_summary(
        output_folder, normal_output, short_mp3_output,
        short_video_output, has_short_video, youtube_file,
        thumbnail_output, settings, synced_files, sync_note, sync_problem,
        timer, youtube_warnings,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C. Files that were already created "
              "stay in the output folder.")