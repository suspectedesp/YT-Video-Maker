"""Estimate BPM and key when the file name does not contain them.

main.py calls detect_beat_info() only if get_beat_info() could not read BPM
and key from the file name. The estimate is shown in a small window so the
user can confirm or correct it before anything is rendered: tempo estimates
are sometimes off by a factor of 2, and the key can be the relative
major/minor.
"""

import os
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, Optional, Tuple, Union

from . import config
from .config import BPM_LIMITS, LOW_KEY_CONFIDENCE
from .time_utils import format_bpm
from .ui_utils import center_window

Number = Union[int, float]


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
    from .beat_analysis import NOTE_NAMES, parse_key_label

    parsed = parse_key_label(label)

    if parsed is None:
        return None

    tonic, mode = parsed

    if mode == "min":
        return NOTE_NAMES[(tonic + 3) % 12] + "maj"

    return NOTE_NAMES[(tonic - 3) % 12] + "min"


def read_values(bpm_text: str, key_text: str) -> Tuple[Number, str]:
    """Check the user's input. Returns (bpm, key) or raises ValueError."""
    from .beat_analysis import NOTE_NAMES, parse_key_label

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


# ============================================================
# CONFIRMATION WINDOW
# ============================================================

PADDING = {"padx": 12, "pady": 6}


def build_tempo_section(window, bpm_var, candidates):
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

    alternatives = candidates[1:3]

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

    if result["key_confidence"] < LOW_KEY_CONFIDENCE:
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
    """Show the estimate and let the user correct it.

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
            "They were estimated from the audio. Please check them."
        ),
        justify="left",
    ).pack(anchor="w", **PADDING)

    bpm_entry = build_tempo_section(window, bpm_var, result["bpm_candidates"])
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
# ENTRY POINT FOR main.py
# ============================================================

def estimate_beat_info(ffmpeg: str, audio_file: str) -> Dict[str, Any]:
    """Run the analysis. Raises ImportError if numpy is missing."""
    from .beat_analysis import analyze_file

    return analyze_file(ffmpeg, audio_file, **analysis_settings())


def detect_beat_info(
    root: tk.Tk, ffmpeg: str, audio_file: str, filename_error: Exception,
) -> Tuple[Optional[Tuple[str, Number, str]], Optional[str]]:
    """Estimate name, BPM and key for a file whose name does not contain them.

    Returns (info, cancel_reason):
      info          (beat_name, bpm, key), or None if nothing can be used
      cancel_reason text for the "cancelled" message if the user cancelled,
                    otherwise None (errors are already shown in a dialog)
    """
    file_name = os.path.basename(audio_file)
    beat_name = os.path.splitext(file_name)[0]

    print("\nThe file name has no BPM and key.")
    print("Estimating them from the audio...")

    try:
        result = estimate_beat_info(ffmpeg, audio_file)

    except ImportError as error:
        messagebox.showerror(
            "BPM and key missing",
            f"{filename_error}\n\n"
            "BPM and key can also be estimated from the audio, but that is "
            f"not possible right now ({error}).\n"
            "Install the requirements with:  pip install -r requirements.txt",
        )
        return None, None

    except Exception as error:
        messagebox.showerror(
            "BPM and key missing",
            f"{filename_error}\n\n"
            "Estimating them from the audio did not work:\n"
            f"{str(error).strip().splitlines()[0]}",
        )
        return None, None

    print(
        f"Estimate: {format_bpm(result['bpm'])} BPM, {result['key']} "
        f"(other tempos: "
        f"{', '.join(format_bpm(v) for v in result['bpm_candidates'][1:])}; "
        f"other keys: {', '.join(result['key_candidates'][1:])})"
    )

    values = ask_confirmation(root, file_name, result)

    if values is None:
        return None, "BPM and key were not confirmed."

    bpm, key = values

    print(f"Using: {format_bpm(bpm)} BPM, {key} (estimated from the audio)")

    return (beat_name, bpm, key), None