"""Beat-Infos aus dem Dateinamen lesen und YOUTUBE.txt erzeugen."""

import os
import re
from tkinter import filedialog

from .config import BASE_FOLDER


def get_beat_info(audio_file):
    """Liest Name, BPM und Key aus dem Dateinamen.

    Erlaubte Formate:
        beatname 140 Fmin
        beatname Fmin 140
        beatname 140bpm Fmin

    Gibt (name, bpm, key) zurück.
    """
    filename = os.path.splitext(os.path.basename(audio_file))[0]
    parts = filename.split()

    if len(parts) < 3:
        raise ValueError(
            "The beat filename needs to contain "
            "the beat name, BPM and key.\n\n"
            "Examples:\n"
            "MyBeat 140 Fmin\n"
            "MyBeat Fmin 140\n"
            "MyBeat 140bpm Fmin"
        )

    bpm_with_suffix = re.fullmatch(r"(\d+)bpm", parts[-2], re.IGNORECASE)

    # beatname 140bpm Fmin
    if bpm_with_suffix:
        bpm = int(bpm_with_suffix.group(1))
        key = parts[-1]

    # beatname 140 Fmin
    elif parts[-2].isdigit():
        bpm = int(parts[-2])
        key = parts[-1]

    # beatname Fmin 140
    elif parts[-1].isdigit():
        bpm = int(parts[-1])
        key = parts[-2]

    else:
        raise ValueError(
            "Could not detect the BPM.\n\n"
            "Use one of these formats:\n"
            "beatname BPM KEY\n"
            "beatname KEY BPM\n"
            "beatname 140bpm KEY"
        )

    if bpm <= 0:
        raise ValueError("The BPM in the filename must be above 0.")

    beat_name_parts = parts[:-2]

    if not beat_name_parts:
        raise ValueError("Could not determine the beat name.")

    return " ".join(beat_name_parts), bpm, key


def get_beat_name(audio_file):
    """Nur der Beat-Name (siehe get_beat_info)."""
    return get_beat_info(audio_file)[0]


def find_shorts_file():
    """Sucht shorts.txt neben dem Skript. Falls nicht vorhanden, wird man gefragt."""
    shorts_file = os.path.join(BASE_FOLDER, "shorts.txt")

    if os.path.isfile(shorts_file):
        return shorts_file

    print("\nshorts.txt not found next to the script.")
    print("Select your shorts.txt manually...")

    shorts_file = filedialog.askopenfilename(
        title="shorts.txt not found - select it manually",
        filetypes=[
            ("Text files", "*.txt"),
            ("All files", "*.*"),
        ],
    )

    if not shorts_file or not os.path.isfile(shorts_file):
        raise FileNotFoundError(
            "No shorts.txt selected.\n\n"
            f"It was not found in:\n{BASE_FOLDER}"
        )

    return shorts_file


def create_youtube_file(shorts_file, output_folder, beat_name):
    """Kopiert shorts_file nach YOUTUBE.txt und ersetzt BEATNAME."""
    with open(shorts_file, "r", encoding="utf-8") as file:
        text = file.read()

    text = text.replace("BEATNAME", beat_name)

    youtube_file = os.path.join(output_folder, "YOUTUBE.txt")

    with open(youtube_file, "w", encoding="utf-8") as file:
        file.write(text)

    return youtube_file