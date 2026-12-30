"""Read beat info from the file name and create YOUTUBE.txt."""

import os
import re
from tkinter import filedialog
from typing import List, Optional, Tuple

from .config import (
    AFTER_TIMESTAMPS,
    BASE_FOLDER,
    BEFORE_TIMESTAMPS,
    CORE_FOLDER,
    YOUTUBE_MAX_DESCRIPTION,
    YOUTUBE_MAX_HASHTAGS,
)


def get_beat_info(audio_file: str) -> Tuple[str, int, str]:
    """Read name, BPM and key from the file name.

    Allowed formats:
        beatname 140 Fmin
        beatname Fmin 140
        beatname 140bpm Fmin

    Returns (name, bpm, key).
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


def locate_shorts_file(beat_folder: str) -> Optional[str]:
    """Look for shorts.txt in the project folder, core/ and the beat's folder."""
    for folder in (BASE_FOLDER, CORE_FOLDER, beat_folder):
        shorts_file = os.path.join(folder, "shorts.txt")

        if os.path.isfile(shorts_file):
            return shorts_file

    return None


def find_shorts_file(beat_folder: str) -> str:
    """Like locate_shorts_file, but asks the user if it's missing."""
    shorts_file = locate_shorts_file(beat_folder)

    if shorts_file:
        return shorts_file

    print("\nshorts.txt not found next to main.py or the beat.")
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
            f"It was not found in:\n{BASE_FOLDER}\n{beat_folder}"
        )

    return shorts_file


def build_youtube_text(timestamps_text: str, beat_name: str) -> str:
    """Assemble the description: before + timestamps + after."""
    parts = [
        BEFORE_TIMESTAMPS.strip("\r\n"),
        timestamps_text.strip("\r\n"),
        AFTER_TIMESTAMPS.strip("\r\n"),
    ]

    # Skip whitespace-only parts
    parts = [part for part in parts if part.strip()]

    text = "\n\n".join(parts) + "\n"

    return text.replace("BEATNAME", beat_name)


def check_youtube_text(text: str) -> List[str]:
    """Check the description against YouTube's limits.

    Returns a list of warnings (empty = everything is fine).
    """
    warnings = []

    length = len(text.strip())

    if length > YOUTUBE_MAX_DESCRIPTION:
        warnings.append(
            f"The description has {length} characters, YouTube allows "
            f"{YOUTUBE_MAX_DESCRIPTION} ({length - YOUTUBE_MAX_DESCRIPTION} "
            "too many). Shorten the texts in config.py or shorts.txt."
        )

    hashtags = re.findall(r"#\w+", text)

    if len(hashtags) > YOUTUBE_MAX_HASHTAGS:
        warnings.append(
            f"The description has {len(hashtags)} hashtags. With more than "
            f"{YOUTUBE_MAX_HASHTAGS}, YouTube ignores all of them."
        )

    angle_brackets = [char for char in "<>" if char in text]

    if angle_brackets:
        warnings.append(
            f"The description contains {' and '.join(angle_brackets)}. "
            "YouTube may reject these characters, so better remove them."
        )

    return warnings


def create_youtube_file(shorts_file: str, output_folder: str,
                        beat_name: str) -> Tuple[str, List[str]]:
    """Create YOUTUBE.txt: BEFORE_TIMESTAMPS + shorts.txt + AFTER_TIMESTAMPS.

    BEATNAME is replaced with the beat name in all parts.

    Returns (path of YOUTUBE.txt, list of limit warnings).
    """
    with open(shorts_file, "r", encoding="utf-8") as file:
        timestamps_text = file.read()

    text = build_youtube_text(timestamps_text, beat_name)

    youtube_file = os.path.join(output_folder, "YOUTUBE.txt")

    with open(youtube_file, "w", encoding="utf-8") as file:
        file.write(text)

    return youtube_file, check_youtube_text(text)