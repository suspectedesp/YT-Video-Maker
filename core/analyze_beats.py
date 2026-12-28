"""Estimate BPM and key for several beats at once.

Start (in the project folder):
    python analyze_beats.py                        choose files in a window
    python analyze_beats.py "D:\\Beats"             all audio files in the folder
    python analyze_beats.py a.mp3 b.wav            single files
    python analyze_beats.py "D:\\Beats" --calibrate

If a file name already contains BPM and key ("Name 140 Fmin"), the estimate
is compared with it and the accuracy is shown at the end. Files without them
get a name suggestion (from the file tags if they contain BPM or key).

--calibrate tries many settings on the beats that have BPM and key in the
file name and tells you which ones fit best. Put those values in
core/config.py (section "BPM and key estimation").
"""

import argparse
import csv
import os
import sys
import time
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy  # noqa: F401  (needed by beat_analysis)
except ImportError:
    print("This tool needs numpy.")
    print("Install it with:  pip install -r requirements.txt")

    if len(sys.argv) == 1:
        input("\nPress Enter to close.")

    sys.exit(1)

from .audio_tags import read_audio_tags
from .auto_beat_info import analysis_settings
from .beat_analysis import (
    KEY_SCORES,
    NOTE_NAMES,
    analyze_features,
    compare_bpm,
    compare_key,
    extract_features,
    parse_key_label,
)
from .beat_info import get_beat_info
from .calibration import calibrate
from .config import AUDIO_EXTENSIONS, BPM_LIMITS, LOW_KEY_CONFIDENCE
from .ffmpeg_tools import find_ffmpeg
from .file_finder import dialog_filetypes
from .time_utils import format_bpm


# ============================================================
# Collect files
# ============================================================

def collect_files(arguments: List[str]) -> List[str]:
    files = []

    for argument in arguments:
        if os.path.isdir(argument):
            for name in sorted(os.listdir(argument)):
                if name.lower().endswith(AUDIO_EXTENSIONS):
                    files.append(os.path.join(argument, name))
        elif os.path.isfile(argument):
            files.append(argument)
        else:
            print(f"Not found, skipped: {argument}")

    return [os.path.abspath(path) for path in files]


def choose_files_in_window() -> List[str]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()

    files = filedialog.askopenfilenames(
        title="Select your beats",
        filetypes=dialog_filetypes("Audio files", AUDIO_EXTENSIONS),
    )

    root.destroy()

    return list(files)


# ============================================================
# BPM and key from the file name
# ============================================================

def read_label(
    path: str,
) -> Tuple[Optional[int], Optional[Tuple[int, str]], Optional[str], str]:
    """Read BPM and key from the file name.

    Returns (bpm, key_tuple, key_text, beat_name). Missing values are None.
    """
    stem = os.path.splitext(os.path.basename(path))[0]

    try:
        name, bpm, key_text = get_beat_info(path)
    except ValueError:
        return None, None, None, stem

    low, high = BPM_LIMITS

    if not low <= bpm <= high:
        return None, None, None, stem

    return bpm, parse_key_label(key_text), key_text, name


def key_text(tuple_):
    tonic, mode = tuple_

    return NOTE_NAMES[tonic] + mode


# ============================================================
# Settings
# ============================================================

def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Estimates BPM and key of your beats."
    )

    parser.add_argument("paths", nargs="*", help="audio files or folders")
    parser.add_argument(
        "--calibrate", action="store_true",
        help="try many settings on beats with BPM and key in the file name",
    )
    parser.add_argument("--no-csv", action="store_true", help="do not write a CSV file")

    parser.add_argument("--bpm-min", type=float)
    parser.add_argument("--bpm-max", type=float)
    parser.add_argument("--prior-center", type=float)
    parser.add_argument("--prior-width", type=float)
    parser.add_argument("--profile", choices=["ks", "temperley", "both"])
    parser.add_argument("--bass-weight", type=float)
    parser.add_argument("--minor-bias", type=float)
    parser.add_argument("--no-hpss", action="store_true")

    return parser.parse_args()


def apply_overrides(settings, args):
    mapping = {
        "bpm_min": args.bpm_min,
        "bpm_max": args.bpm_max,
        "prior_center": args.prior_center,
        "prior_width": args.prior_width,
        "profile": args.profile,
        "bass_weight": args.bass_weight,
        "minor_bias": args.minor_bias,
    }

    for name, value in mapping.items():
        if value is not None:
            settings[name] = value

    if args.no_hpss:
        settings["hpss"] = False

    return settings


# ============================================================
# Analysis
# ============================================================

def extract_all(ffmpeg, paths, settings, hpss_modes):
    """Compute the features of all files. A failed file does not stop the rest."""
    items = []
    start = time.time()

    for number, path in enumerate(paths, 1):
        name = os.path.basename(path)
        began = time.time()

        print(f"[{number}/{len(paths)}] {name} ... ", end="", flush=True)

        item = {"path": path}

        try:
            item["features"] = extract_features(
                ffmpeg, path, hpss_modes,
                bpm_min=settings["bpm_min"],
                bpm_max=settings["bpm_max"],
                max_seconds=settings["max_seconds"],
            )
            print(f"{time.time() - began:.1f}s")
        except Exception as error:
            item["error"] = str(error).strip().splitlines()[0]
            print(f"failed ({item['error']})")

        items.append(item)

    print(f"\nDone in {time.time() - start:.0f}s.")

    return items


def labeled_features(items):
    """(features, bpm, key) of every analyzed file, for the calibration."""
    labeled = []

    for item in items:
        if "features" in item:
            bpm, key, _, _ = read_label(item["path"])
            labeled.append((item["features"], bpm, key))

    return labeled


def build_rows(items: List[Dict[str, Any]],
               settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rate all files with the current settings."""
    rows = []

    for item in items:
        path = item["path"]
        bpm_label, key_label, key_label_text, beat_name = read_label(path)

        tags = item.get("tags", {})

        row = {
            "file": os.path.basename(path),
            "path": path,
            "beat_name": beat_name,
            "bpm_label": bpm_label,
            "key_label": key_label,
            "key_label_text": key_label_text,
            "tag_bpm": tags.get("bpm"),
            "tag_key": tags.get("key"),
            "error": item.get("error"),
        }

        result = None

        if "features" in item:
            try:
                result = analyze_features(item["features"], **settings)
            except Exception as error:
                row["error"] = str(error).strip().splitlines()[0]

        if result is not None:
            row.update(
                bpm=result["bpm"],
                bpm_alternatives=result["bpm_candidates"][1:],
                bpm_confidence=result["bpm_confidence"],
                key=result["key"],
                key_alternatives=result["key_candidates"][1:],
                key_confidence=result["key_confidence"],
                seconds=result["seconds"],
            )

            row["bpm_result"] = (
                compare_bpm(result["bpm"], bpm_label) if bpm_label else None
            )
            row["key_result"] = (
                compare_key(parse_key_label(result["key"]), key_label)
                if key_label else None
            )

        rows.append(row)

    return rows


# ============================================================
# Output
# ============================================================

def bpm_check_text(row):
    result = row["bpm_result"]

    if result is None:
        return None

    if result == "exact":
        return "BPM ok"

    if result == "close":
        return f"BPM close ({format_bpm(row['bpm'])})"

    in_alternatives = any(
        abs(alt - row["bpm_label"]) <= 0.5 for alt in row["bpm_alternatives"]
    )
    hint = ", label is an alternative" if in_alternatives else ""

    names = {"double": "BPM double", "half": "BPM half", "wrong": "BPM wrong"}

    return names[result] + hint


def key_check_text(row):
    result = row["key_result"]

    if result is None:
        return None

    names = {
        "exact": "key ok",
        "fifth": "key off by a fifth",
        "relative": "key relative major/minor",
        "parallel": "key parallel major/minor",
        "wrong": "key wrong",
    }

    return names[result]


def suggested_name(row):
    """File name with BPM and key. Tag values win over the estimate."""
    bpm = row["tag_bpm"] or row["bpm"]
    key = row["tag_key"] or row["key"]

    return f"{row['beat_name']} {round(bpm)} {key}"


def print_table(rows):
    width = min(34, max(len(row["file"]) for row in rows))

    print()
    print(
        f"{'#':>3}  {'File':<{width}}  {'BPM':>6}  {'Alt. BPM':<10}  "
        f"{'Key':<6}  {'Alt. keys':<13}  Check"
    )
    print("-" * (width + 62))

    for number, row in enumerate(rows, 1):
        name = row["file"]

        if len(name) > width:
            name = name[: width - 1] + "~"

        if row["error"]:
            print(f"{number:>3}  {name:<{width}}  failed: {row['error']}")
            continue

        key = row["key"] + ("?" if row["key_confidence"] < LOW_KEY_CONFIDENCE else "")

        parts = [part for part in (bpm_check_text(row), key_check_text(row)) if part]

        if parts:
            check = " | ".join(parts)
        else:
            check = f"suggestion: {suggested_name(row)}"

        print(
            f"{number:>3}  {name:<{width}}  {format_bpm(row['bpm']):>6}  "
            f"{' '.join(format_bpm(a) for a in row['bpm_alternatives']):<10}  "
            f"{key:<6}  {' '.join(row['key_alternatives']):<13}  {check}"
        )

    print()
    print("A '?' behind the key means the top two keys were almost tied.")


def print_summary(rows):
    bpm_rows = [r for r in rows if r.get("bpm_result")]
    key_rows = [r for r in rows if r.get("key_result")]

    if not bpm_rows and not key_rows:
        print("\nNo file name contained BPM and key, so there is nothing to compare.")
        return

    print("\nAccuracy against the file names:")

    if bpm_rows:
        counts = Counter(r["bpm_result"] for r in bpm_rows)
        n = len(bpm_rows)

        print(
            f"  BPM ({n} files): exact {counts['exact']}, close {counts['close']}, "
            f"double {counts['double']}, half {counts['half']}, wrong {counts['wrong']}"
        )
        print(
            f"        exact or within 4%: {100 * (counts['exact'] + counts['close']) / n:.0f}%,"
            f"  correct up to a factor of 2: "
            f"{100 * (n - counts['wrong']) / n:.0f}%"
        )

    if key_rows:
        counts = Counter(r["key_result"] for r in key_rows)
        n = len(key_rows)
        score = sum(KEY_SCORES[r["key_result"]] for r in key_rows) / n

        print(
            f"  Key ({n} files): exact {counts['exact']}, fifth {counts['fifth']}, "
            f"relative {counts['relative']}, parallel {counts['parallel']}, "
            f"wrong {counts['wrong']}"
        )
        print(
            f"        exact: {100 * counts['exact'] / n:.0f}%,  "
            f"weighted score (MIREX): {score:.2f}"
        )

        if counts["relative"] >= max(2, n // 5):
            print(
                "        Many relative major/minor mix-ups. Try --calibrate, "
                "it can adjust ANALYSIS_MINOR_BIAS."
            )


def write_csv(rows: List[Dict[str, Any]], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")

        writer.writerow([
            "file", "bpm", "bpm_alternatives", "key", "key_alternatives",
            "bpm_label", "key_label", "bpm_check", "key_check",
            "bpm_confidence", "key_confidence", "suggested_name", "error",
            "tag_bpm", "tag_key",
        ])

        for row in rows:
            tag_values = [
                format_bpm(row["tag_bpm"]) if row["tag_bpm"] else "",
                row["tag_key"] or "",
            ]

            if row["error"]:
                writer.writerow(
                    [row["file"]] + [""] * 11 + [row["error"]] + tag_values
                )
                continue

            suggestion = ""

            if not row["bpm_label"] and not row["key_label"]:
                suggestion = suggested_name(row)

            writer.writerow([
                row["file"],
                format_bpm(row["bpm"]),
                " ".join(format_bpm(a) for a in row["bpm_alternatives"]),
                row["key"],
                " ".join(row["key_alternatives"]),
                row["bpm_label"] or "",
                row["key_label_text"] or "",
                row["bpm_result"] or "",
                row["key_result"] or "",
                f"{row['bpm_confidence']:.2f}",
                f"{row['key_confidence']:.3f}",
                suggestion,
                "",
                *tag_values,
            ])


# ============================================================
# Start
# ============================================================

def wait_for_enter(interactive):
    if interactive:
        input("\nPress Enter to close.")


def main() -> int:
    args = parse_arguments()
    interactive = not args.paths

    print("=" * 60)
    print("YT-VIDEO-MAKER  |  BPM and key analysis")
    print("=" * 60)

    ffmpeg, ffprobe = find_ffmpeg()

    if ffmpeg is None:
        print(
            "\nFFmpeg was not found.\n"
            "Put ffmpeg and ffprobe next to analyze_beats.py, "
            "or install them so that they are in your PATH."
        )
        wait_for_enter(interactive)
        return 1

    paths = collect_files(args.paths) if args.paths else choose_files_in_window()

    if not paths:
        print("\nCancelled: no beats selected.")
        wait_for_enter(interactive)
        return 1

    print(f"\n{len(paths)} file(s)\n")

    settings = apply_overrides(analysis_settings(), args)

    hpss_modes = (True, False) if args.calibrate else (settings["hpss"],)
    items = extract_all(ffmpeg, paths, settings, hpss_modes)

    if args.calibrate:
        calibrate(labeled_features(items), settings)
        wait_for_enter(interactive)
        return 0

    for item in items:
        item["tags"] = read_audio_tags(ffprobe, item["path"])

    rows = build_rows(items, settings)

    print_table(rows)
    print_summary(rows)

    if not args.no_csv:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = os.path.join(
            os.path.dirname(paths[0]), f"beat_analysis_{stamp}.csv"
        )

        try:
            write_csv(rows, csv_path)
            print(f"\nCSV saved:\n{csv_path}")
        except OSError as error:
            print(f"\nCould not write the CSV file: {error}")

    wait_for_enter(interactive)
    return 0
