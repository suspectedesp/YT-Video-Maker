"""Names of notes and keys (no numpy needed)."""

import re
from typing import Optional, Tuple

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

FLAT_TO_SHARP = {
    "DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#",
    "CB": "B", "FB": "E", "E#": "F", "B#": "C",
}


def parse_key_label(text: str) -> Optional[Tuple[int, str]]:
    """Read names like 'Fmin', 'F#m', 'Gbmaj', 'A minor'.

    Returns (root note 0-11, 'min' or 'maj'), or None.
    Without a suffix the key is major, a lowercase 'm' means minor.
    """
    match = re.fullmatch(
        r"\s*([A-Ga-g])([#b\u266f\u266d]?)\s*([A-Za-z\-]*)\s*", text or ""
    )

    if not match:
        return None

    letter, accidental, mode_text = match.groups()

    note = letter.upper()
    if accidental in ("#", "\u266f"):
        note += "#"
    elif accidental in ("b", "\u266d"):
        note += "b"

    note = FLAT_TO_SHARP.get(note.upper(), note) if "b" in note else note
    note = FLAT_TO_SHARP.get(note, note)

    if note not in NOTE_NAMES:
        return None

    lowered = mode_text.lower()

    if mode_text == "M" or lowered in ("maj", "major", "ma", ""):
        mode = "maj"
    elif mode_text == "m" or lowered in ("min", "minor", "mi", "-"):
        mode = "min"
    else:
        return None

    return NOTE_NAMES.index(note), mode
