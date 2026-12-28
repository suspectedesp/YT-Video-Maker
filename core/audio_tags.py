"""Read BPM and key from the metadata of an audio file (no numpy needed)."""

import os
import re
import struct
from typing import Any, BinaryIO, Dict, Iterator, Optional, Tuple

from .config import BPM_LIMITS
from .ffmpeg_tools import read_media_tags
from .key_names import NOTE_NAMES, parse_key_label

BPM_TAGS = ("TBPM", "BPM", "TEMPO", "TMPO", "WM/BEATSPERMINUTE")
KEY_TAGS = ("TKEY", "INITIALKEY", "INITIAL_KEY", "KEY", "WM/INITIALKEY")


# ============================================================
# TAG VALUES
# ============================================================

def parse_tag_bpm(text: str) -> Optional[float]:
    """'140', '140.00' or '87,5'. None if unreadable or outside BPM_LIMITS."""
    try:
        bpm = float(text.strip().replace(",", "."))
    except ValueError:
        return None

    low, high = BPM_LIMITS

    return bpm if low <= bpm <= high else None


def camelot_key(number: int, letter: str) -> Optional[str]:
    """Camelot code, for example 8 and 'A' -> 'Amin'."""
    if not 1 <= number <= 12:
        return None

    steps = 7 * (number - 8)

    if letter == "A":
        return NOTE_NAMES[(9 + steps) % 12] + "min"

    return NOTE_NAMES[steps % 12] + "maj"


def parse_tag_key(text: str) -> Optional[str]:
    """Key names, Camelot (4A) and Open Key (9m) -> 'Fmin'."""
    parsed = parse_key_label(text)

    if parsed:
        tonic, mode = parsed
        return NOTE_NAMES[tonic] + mode

    match = re.fullmatch(r"\s*(\d{1,2})\s*([ABMD])\s*", text or "", re.IGNORECASE)

    if not match:
        return None

    number, letter = int(match.group(1)), match.group(2).upper()

    if letter in "AB":
        return camelot_key(number, letter)

    if not 1 <= number <= 12:
        return None

    # Open Key: same wheel as Camelot, but it starts at another position
    return camelot_key((number + 6) % 12 + 1, "A" if letter == "M" else "B")


def key_from_tags(tags: Dict[str, str]) -> Optional[str]:
    present = [tags[name] for name in KEY_TAGS if name in tags]

    for text in present:
        key = parse_tag_key(text)

        if key:
            return key

    if present:
        return None

    # Some programs write the key into the comment: "4A - 7"
    match = re.match(r"\s*(\d{1,2}[AB])\b", tags.get("COMMENT", ""))

    return parse_tag_key(match.group(1)) if match else None


# ============================================================
# VALUES THAT FFPROBE DOES NOT SHOW
# ============================================================

def mp4_atoms(file: BinaryIO, start: int,
              end: int) -> Iterator[Tuple[bytes, int, int]]:
    """(name, start of the content, end) of all atoms between start and end."""
    while start + 8 <= end:
        file.seek(start)
        size, name = struct.unpack(">I4s", file.read(8))
        header = 8

        if size == 1:  # 64-bit size follows
            size = struct.unpack(">Q", file.read(8))[0]
            header = 16
        elif size == 0:  # up to the end
            size = end - start

        if size < header or start + size > end:
            return

        yield name, start + header, start + size
        start += size


def read_mp4_tempo(path: str) -> Optional[int]:
    """Tempo from the 'tmpo' atom of an M4A/MP4 file."""
    try:
        with open(path, "rb") as file:
            if file.read(8)[4:] != b"ftyp":
                return None

            start, end = 0, os.path.getsize(path)

            for wanted in (b"moov", b"udta", b"meta", b"ilst", b"tmpo", b"data"):
                for name, content, content_end in mp4_atoms(file, start, end):
                    if name == wanted:
                        break
                else:
                    return None

                # 'meta' has 4 extra bytes before its children
                start = content + (4 if wanted == b"meta" else 0)
                end = content_end

            # 'data' starts with 8 bytes for type and language
            file.seek(start + 8)
            value = file.read(min(8, max(0, end - start - 8)))

            return int.from_bytes(value, "big") or None

    except (OSError, struct.error):
        return None


def read_acid_tempo(path: str) -> Optional[float]:
    """Tempo from the 'acid' chunk of a WAV file (loops, not one-shots)."""
    try:
        with open(path, "rb") as file:
            header = file.read(12)

            if header[:4] != b"RIFF" or header[8:] != b"WAVE":
                return None

            while True:
                name, size = struct.unpack("<4sI", file.read(8))

                if name == b"acid":
                    values = struct.unpack("<IHHfIHHf", file.read(24))
                    one_shot = values[0] & 1

                    return None if one_shot else values[-1]

                file.seek(size + size % 2, os.SEEK_CUR)

    except (OSError, struct.error):  # struct.error: end of the file
        return None


# ============================================================
# ENTRY POINT
# ============================================================

def read_audio_tags(ffprobe: str, path: str) -> Dict[str, Any]:
    """{"bpm": float or None, "key": 'Fmin' or None}. Never raises."""
    tags = read_media_tags(ffprobe, path)

    texts = [tags[name] for name in BPM_TAGS if name in tags]
    texts += [
        str(value)
        for value in (read_mp4_tempo(path), read_acid_tempo(path))
        if value is not None
    ]

    bpm = next((b for b in map(parse_tag_bpm, texts) if b is not None), None)

    return {"bpm": bpm, "key": key_from_tags(tags)}
