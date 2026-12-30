"""Find BPM and key when the file name does not contain them.

main.py calls detect_beat_info() only if get_beat_info() could not read BPM
and key from the file name. Values stored in the file's tags come first, the
rest is estimated from the audio. The result is shown in a small window so
the user can confirm or correct it before anything is rendered: tempo
estimates are sometimes off by a factor of 2, and the key can be the relative
major/minor.
"""

import os
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, Optional, Tuple, Union

from . import config
from .audio_tags import read_audio_tags
from .config import BPM_LIMITS, LOW_KEY_CONFIDENCE
from .key_names import NOTE_NAMES, parse_key_label
from .time_utils import format_bpm
from .ui_utils import center_window

Number = Union[int, float]

FROM_TAGS = "from the file tags"
FROM_AUDIO = "estimated from the audio"


# ============================================================
# SETTINGS
# ============================================================

def analysis_settings() -> Dict[str, Any]:
    """Analysis settings from core/config.py.

    Settings missing there fall back to the defaults of beat_analysis, so
    this also works with a config.py from an older version.
    """
    from .beat_analysis import DEFAULTS

    names = {
        "bpm_min": "ANALYSIS_BPM_MIN",
        "bpm_max": "ANALYSIS_BPM_MAX",
        "prior_center": "ANALYSIS_PRIOR_CENTER",
        "prior_width": "ANALYSIS_PRIOR_WIDTH",
        "profile": "ANALYSIS_KEY_PROFILE",
        "bass_weight": "ANALYSIS_BASS_WEIGHT",
        "minor_bias": "ANALYSIS_MINOR_BIAS",
        "hpss": "ANALYSIS_HPSS",
        "max_seconds": "ANALYSIS_MAX_SECONDS",
    }

    return {
        option: getattr(config, constant, DEFAULTS[option])
        for option, constant in names.items()
    }


# ============================================================
# VALUE HELPERS (no window needed)
# ============================================================

def normalize_bpm(value: float) -> Number:
    """140.02 -> 140, 113.3 stays 113.3."""
    if abs(value - round(value)) <= 0.25:
        return int(round(value))

    return round(float(value), 1)


def relative_key(label: str) -> Optional[str]:
    """Fmin -> G#maj, G#maj -> Fmin. None if the label cannot be read."""
    parsed = parse_key_label(label)

    if parsed is None:
        return None

    tonic, mode = parsed

    if mode == "min":
        return NOTE_NAMES[(tonic + 3) % 12] + "maj"

    return NOTE_NAMES[(tonic - 3) % 12] + "min"


def read_values(bpm_text: str, key_text: str) -> Tuple[Number, str]:
    """Check the user's input. Returns (bpm, key) or raises ValueError."""
    try:
        bpm = float(bpm_text.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError("The BPM must be a number, for example 140.") from error

    low, high = BPM_LIMITS

    if not low <= bpm <= high:
        raise ValueError(f"The BPM must be between {low} and {high}.")

    parsed = parse_key_label(key_text)

    if parsed is None:
        raise ValueError(
            "The key could not be read. Use something like Fmin, F#maj or Bbm."
        )

    tonic, mode = parsed

    return normalize_bpm(bpm), NOTE_NAMES[tonic] + mode


def resolve_values(bpm_text: str, key_text: str,
                   known: Optional[Tuple[Number, str]]) -> Tuple[Number, str]:
    """Like read_values, but keeps unchanged values from the file name.

    known is (bpm, key) from the file name. Those are used as they are, even
    outside BPM_LIMITS or with an unusual key.
    """
    if known is not None:
        texts = (bpm_text.strip(), key_text.strip())

        if texts == (format_bpm(known[0]), known[1]):
            return known

    return read_values(bpm_text, key_text)


def tempo_conflict(tag_bpm: float, audio_bpm: float) -> bool:
    """True if the tempos differ by more than 4% and not by a factor of 2."""
    return all(
        abs(tag_bpm - factor * audio_bpm) > 0.04 * factor * audio_bpm
        for factor in (0.5, 1, 2)
    )


def merge_values(tags: Dict[str, Any],
                 estimate: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Combine tag values with the audio estimate, separately for BPM and key.

    Tag values win, the estimates become alternatives. estimate is None if
    the audio could not be analyzed. Returns None if a value is missing.
    """
    tag_bpm, tag_key = tags["bpm"], tags["key"]

    if estimate is None and (tag_bpm is None or tag_key is None):
        return None

    bpm_candidates = list(estimate["bpm_candidates"]) if estimate else []
    key_candidates = list(estimate["key_candidates"]) if estimate else []
    conflict = None

    if tag_bpm is not None:
        if estimate and tempo_conflict(tag_bpm, estimate["bpm"]):
            conflict = (
                f"The file tags say {format_bpm(tag_bpm)} BPM, but the audio "
                f"sounds like {format_bpm(estimate['bpm'])} BPM."
            )

        bpm_candidates = [tag_bpm] + [
            bpm for bpm in bpm_candidates if abs(bpm - tag_bpm) > 0.5
        ]

    if tag_key is not None:
        key_candidates = [tag_key] + [
            key for key in key_candidates if key != tag_key
        ]

    return {
        "bpm": bpm_candidates[0],
        "bpm_candidates": bpm_candidates,
        "bpm_source": FROM_AUDIO if tag_bpm is None else FROM_TAGS,
        "bpm_conflict": conflict,
        "key": key_candidates[0],
        "key_candidates": key_candidates,
        "key_source": FROM_AUDIO if tag_key is None else FROM_TAGS,
        "key_uncertain": (
            tag_key is None and estimate["key_confidence"] < LOW_KEY_CONFIDENCE
        ),
    }


# ============================================================
# CONFIRMATION WINDOW
# ============================================================

PADDING = {"padx": 12, "pady": 6}


def build_tempo_section(window, bpm_var, result):
    """Returns the BPM entry field."""

    def scale_bpm(factor):
        try:
            value = float(bpm_var.get().strip().replace(",", ".")) * factor
        except ValueError:
            return

        bpm_var.set(format_bpm(normalize_bpm(value)))

    bpm_frame = tk.LabelFrame(window, text="Tempo")
    bpm_frame.pack(fill="x", **PADDING)

    tk.Label(bpm_frame, text="BPM:").grid(row=0, column=0, padx=(12, 4), pady=8)
    bpm_entry = tk.Entry(bpm_frame, textvariable=bpm_var, width=8)
    bpm_entry.grid(row=0, column=1, pady=8)

    tk.Button(bpm_frame, text="/ 2", width=4, command=lambda: scale_bpm(0.5)).grid(
        row=0, column=2, padx=(10, 2)
    )
    tk.Button(bpm_frame, text="x 2", width=4, command=lambda: scale_bpm(2)).grid(
        row=0, column=3, padx=2
    )

    alternatives = result["bpm_candidates"][1:3]

    if alternatives:
        tk.Label(bpm_frame, text="Other candidates:").grid(
            row=0, column=4, padx=(14, 4)
        )

        for number, value in enumerate(alternatives):
            tk.Button(
                bpm_frame, text=format_bpm(value), width=6,
                command=lambda v=value: bpm_var.set(format_bpm(normalize_bpm(v))),
            ).grid(row=0, column=5 + number, padx=2, pady=8)

    tk.Label(
        bpm_frame,
        text=(
            "Tempo estimates are sometimes off by a factor of 2 "
            "(70 instead of 140). Use / 2 or x 2 if the number feels wrong."
        ),
        fg="gray40", justify="left", wraplength=470,
    ).grid(row=1, column=0, columnspan=8, sticky="w", padx=12, pady=(0, 8))

    if result["bpm_conflict"]:
        tk.Label(
            bpm_frame, text=result["bpm_conflict"],
            fg="red3", justify="left", wraplength=470,
        ).grid(row=2, column=0, columnspan=8, sticky="w", padx=12, pady=(0, 8))

    return bpm_entry


def build_key_section(window, key_var, result):
    def switch_to_relative():
        other = relative_key(key_var.get())

        if other:
            key_var.set(other)

    key_frame = tk.LabelFrame(window, text="Key")
    key_frame.pack(fill="x", **PADDING)

    tk.Label(key_frame, text="Key:").grid(row=0, column=0, padx=(12, 4), pady=8)
    tk.Entry(key_frame, textvariable=key_var, width=8).grid(row=0, column=1, pady=8)

    tk.Button(
        key_frame, text="Relative", width=8, command=switch_to_relative
    ).grid(row=0, column=2, padx=(10, 2))

    key_alternatives = result["key_candidates"][1:3]

    if key_alternatives:
        tk.Label(key_frame, text="Other candidates:").grid(
            row=0, column=3, padx=(14, 4)
        )

        for number, label in enumerate(key_alternatives):
            tk.Button(
                key_frame, text=label, width=6,
                command=lambda v=label: key_var.set(v),
            ).grid(row=0, column=4 + number, padx=2, pady=8)

    key_note = (
        "Minor and its relative major are often mixed up (Fmin and G#maj). "
        "'Relative' switches between them."
    )

    if result["key_uncertain"]:
        key_note = "The key estimate is uncertain. " + key_note

    tk.Label(
        key_frame, text=key_note, fg="gray40", justify="left", wraplength=470,
    ).grid(row=1, column=0, columnspan=8, sticky="w", padx=12, pady=(0, 8))


def build_buttons(window, confirm, cancel):
    buttons = tk.Frame(window)
    buttons.pack(fill="x", padx=12, pady=(6, 12))

    tk.Button(buttons, text="Use these values", width=16, command=confirm).pack(
        side="right"
    )
    tk.Button(buttons, text="Cancel", width=10, command=cancel).pack(
        side="right", padx=(0, 8)
    )


def ask_confirmation(root: tk.Tk, file_name: str,
                     result: Dict[str, Any]) -> Optional[Tuple[Number, str]]:
    """Show the values (see merge_values) and let the user correct them.

    Returns (bpm, key), or None if the window was cancelled.
    """
    window = tk.Toplevel(root)
    window.title("BPM and key")
    window.resizable(False, False)

    answer = {"value": None}

    bpm_var = tk.StringVar(value=format_bpm(normalize_bpm(result["bpm"])))
    key_var = tk.StringVar(value=result["key"])

    def finish(value):
        answer["value"] = value
        window.destroy()

    def confirm(event=None):
        try:
            values = read_values(bpm_var.get(), key_var.get())
        except ValueError as error:
            messagebox.showerror("Invalid input", str(error), parent=window)
            return

        finish(values)

    def cancel(event=None):
        finish(None)

    window.protocol("WM_DELETE_WINDOW", cancel)
    window.bind("<Escape>", cancel)
    window.bind("<Return>", confirm)

    tk.Label(
        window,
        text=(
            f"'{file_name}' has no BPM and key in its name.\n"
            f"BPM: {result['bpm_source']}. Key: {result['key_source']}.\n"
            "Please check them."
        ),
        justify="left",
    ).pack(anchor="w", **PADDING)

    bpm_entry = build_tempo_section(window, bpm_var, result)
    build_key_section(window, key_var, result)
    build_buttons(window, confirm, cancel)

    center_window(window)

    window.lift()
    window.focus_force()

    bpm_entry.focus_set()
    bpm_entry.select_range(0, "end")

    root.wait_window(window)

    return answer["value"]


# ============================================================
# FINDING THE VALUES
# ============================================================

class BeatInfoError(Exception):
    """BPM and key could not be found, the text explains why."""


def estimate_beat_info(ffmpeg: str, audio_file: str) -> Dict[str, Any]:
    """Run the analysis. Raises ImportError if numpy is missing."""
    from .beat_analysis import analyze_file

    return analyze_file(ffmpeg, audio_file, **analysis_settings())


def suggest_beat_info(ffmpeg: str, ffprobe: str, audio_file: str,
                      filename_error: Exception) -> Dict[str, Any]:
    """Find BPM and key in the file tags and the audio.

    Returns the result of merge_values. Raises BeatInfoError if a value is
    missing; filename_error becomes part of its text.
    """
    print("\nThe file name has no BPM and key.")

    tags = read_audio_tags(ffprobe, audio_file)
    has_all_tags = tags["bpm"] is not None and tags["key"] is not None

    print("Estimating them from the audio...")

    estimate = None

    try:
        estimate = estimate_beat_info(ffmpeg, audio_file)

    except ImportError as error:
        if not has_all_tags:
            raise BeatInfoError(
                f"{filename_error}\n\n"
                "BPM and key can also be estimated from the audio, but that is "
                f"not possible right now ({error}).\n"
                "Install the requirements with:  pip install -r requirements.txt"
            ) from error

        print(f"Not possible ({error}), using the file tags only.")

    except Exception as error:
        reason = (str(error).strip() or repr(error)).splitlines()[0]

        if not has_all_tags:
            raise BeatInfoError(
                f"{filename_error}\n\n"
                "Estimating them from the audio did not work:\n"
                f"{reason}"
            ) from error

        print(f"Not possible ({reason}), using the file tags only.")

    result = merge_values(tags, estimate)

    print(
        f"Suggestion: {format_bpm(result['bpm'])} BPM ({result['bpm_source']}), "
        f"{result['key']} ({result['key_source']})"
    )
    print(
        "Other candidates: "
        f"{', '.join(format_bpm(v) for v in result['bpm_candidates'][1:]) or '-'}; "
        f"{', '.join(result['key_candidates'][1:]) or '-'}"
    )

    if result["bpm_conflict"]:
        print(result["bpm_conflict"])

    return result


def detect_beat_info(
    root: tk.Tk, ffmpeg: str, audio_file: str, filename_error: Exception,
    ffprobe: str,
) -> Tuple[Optional[Tuple[str, Number, str]], Optional[str]]:
    """Find name, BPM and key for a file whose name does not contain them.

    Returns (info, cancel_reason):
      info          (beat_name, bpm, key), or None if nothing can be used
      cancel_reason text for the "cancelled" message if the user cancelled,
                    otherwise None (errors are already shown in a dialog)
    """
    file_name = os.path.basename(audio_file)
    beat_name = os.path.splitext(file_name)[0]

    try:
        result = suggest_beat_info(ffmpeg, ffprobe, audio_file, filename_error)
    except BeatInfoError as error:
        messagebox.showerror("BPM and key missing", str(error))
        return None, None

    values = ask_confirmation(root, file_name, result)

    if values is None:
        return None, "BPM and key were not confirmed."

    bpm, key = values

    print(f"Using: {format_bpm(bpm)} BPM, {key}")

    return (beat_name, bpm, key), None
