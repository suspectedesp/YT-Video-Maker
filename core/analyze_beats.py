"""Schätzt BPM und Key für mehrere Beats auf einmal.

Start:
    python analyze_beats.py                        Dateien im Fenster auswählen
    python analyze_beats.py "D:\\Beats"             alle Audiodateien im Ordner
    python analyze_beats.py a.mp3 b.wav            einzelne Dateien
    python analyze_beats.py "D:\\Beats" --calibrate

Hat ein Dateiname schon BPM und Key ("Name 140 Fmin"), wird die Schätzung
damit verglichen und am Ende steht eine Trefferquote. Dateien ohne Angaben
bekommen einen Namensvorschlag.

Mit --calibrate probiert das Programm viele Einstellungen an den Beats mit
Angaben im Dateinamen durch und sagt dir, welche am besten passen. Die Werte
trägst du in config.py ein (Abschnitt "BPM- und Key-Erkennung").
"""

import argparse
import csv
import itertools
import os
import sys
import time
from collections import Counter
from datetime import datetime

try:
    import numpy  # noqa: F401  (wird von beat_analysis gebraucht)
except ImportError:
    print("This tool needs numpy.")
    print("Install it with:  pip install -r requirements.txt")

    if len(sys.argv) == 1:
        input("\nPress Enter to close.")

    sys.exit(1)

from .auto_beat_info import analysis_settings
from .beat_analysis import (
    KEY_SCORES,
    NOTE_NAMES,
    analyze_features,
    choose_key,
    choose_tempo,
    compare_bpm,
    compare_key,
    extract_features,
    parse_key_label,
)
from .beat_info import get_beat_info
from .ffmpeg_tools import find_ffmpeg

AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a", ".flac")

# Darunter gilt die Key-Schätzung als unsicher (Abstand zur zweitbesten Tonart)
LOW_KEY_CONFIDENCE = 0.05


# ============================================================
# Dateien sammeln
# ============================================================

def collect_files(arguments):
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


def choose_files_in_window():
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()

    files = filedialog.askopenfilenames(
        title="Select your beats",
        filetypes=[
            ("Audio files", "*.mp3 *.wav *.m4a *.flac"),
            ("All files", "*.*"),
        ],
    )

    root.destroy()

    return list(files)


# ============================================================
# Angaben aus dem Dateinamen
# ============================================================

def read_label(path):
    """Liest BPM und Key aus dem Dateinamen.

    Gibt (bpm, key_tuple, key_text, beat_name) zurück. Fehlt etwas,
    steht an der Stelle None.
    """
    stem = os.path.splitext(os.path.basename(path))[0]

    try:
        name, bpm, key_text = get_beat_info(path)
    except ValueError:
        return None, None, None, stem

    if not 40 <= bpm <= 300:
        return None, None, None, stem

    return bpm, parse_key_label(key_text), key_text, name


def key_text(tuple_):
    tonic, mode = tuple_

    return NOTE_NAMES[tonic] + mode


# ============================================================
# Einstellungen
# ============================================================

def settings_from_config():
    """Settings from core/config.py (missing ones fall back to the defaults)."""
    return analysis_settings()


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
# Analyse
# ============================================================

def extract_all(ffmpeg, paths, settings, hpss_modes):
    """Berechnet die Merkmale aller Dateien. Fehler bremsen nicht den Rest."""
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


def build_rows(items, settings):
    """Bewertet alle Dateien mit den aktuellen Einstellungen."""
    rows = []

    for item in items:
        path = item["path"]
        bpm_label, key_label, key_label_text, beat_name = read_label(path)

        row = {
            "file": os.path.basename(path),
            "path": path,
            "beat_name": beat_name,
            "bpm_label": bpm_label,
            "key_label": key_label,
            "key_label_text": key_label_text,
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
# Ausgabe
# ============================================================

def fmt_bpm(value):
    return f"{value:g}" if abs(value - round(value)) < 0.05 else f"{value:.1f}"


def bpm_check_text(row):
    result = row["bpm_result"]

    if result is None:
        return None

    if result == "exact":
        return "BPM ok"

    if result == "close":
        return f"BPM close ({fmt_bpm(row['bpm'])})"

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
            suggestion = (
                f"{row['beat_name']} {round(row['bpm'])} {row['key']}"
            )
            check = f"suggestion: {suggestion}"

        print(
            f"{number:>3}  {name:<{width}}  {fmt_bpm(row['bpm']):>6}  "
            f"{' '.join(fmt_bpm(a) for a in row['bpm_alternatives']):<10}  "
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


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")

        writer.writerow([
            "file", "bpm", "bpm_alternatives", "key", "key_alternatives",
            "bpm_label", "key_label", "bpm_check", "key_check",
            "bpm_confidence", "key_confidence", "suggested_name", "error",
        ])

        for row in rows:
            if row["error"]:
                writer.writerow([row["file"]] + [""] * 11 + [row["error"]])
                continue

            suggestion = ""

            if not row["bpm_label"] and not row["key_label"]:
                suggestion = f"{row['beat_name']} {round(row['bpm'])} {row['key']}"

            writer.writerow([
                row["file"],
                fmt_bpm(row["bpm"]),
                " ".join(fmt_bpm(a) for a in row["bpm_alternatives"]),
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
            ])


# ============================================================
# Kalibrierung
# ============================================================

def tempo_trial(items, center, width):
    """Ergebnis für ein Tempo-Prior: (Punkte, Zähler)."""
    counts = Counter(
        compare_bpm(choose_tempo(f["grid"], f["scores"], center, width)["bpm"], bpm)
        for f, bpm in items
    )

    return counts["exact"] + 0.5 * counts["close"], counts


def key_trial(items, profile, bass_weight, minor_bias, hpss):
    """Ergebnis für Key-Einstellungen: (gewichtete Wertung, Zähler)."""
    counts = Counter()
    total = 0.0

    for f, truth in items:
        chroma, bass, _ = f["key"][hpss]
        guess = choose_key(chroma, bass, profile, bass_weight, minor_bias)["key"]
        outcome = compare_key(parse_key_label(guess), truth)

        counts[outcome] += 1
        total += KEY_SCORES[outcome]

    return total / len(items), counts


def calibrate_tempo(items, settings):
    current = (settings["prior_center"], settings["prior_width"])
    now_score, now_counts = tempo_trial(items, *current)

    options = []

    for center, width in itertools.product(
        (90, 100, 110, 120, 130, 140, 150, 160), (0.5, 0.7, 0.8, 0.9, 1.2)
    ):
        score, counts = tempo_trial(items, center, width)

        # Bei gleicher Punktzahl gewinnt, was den aktuellen Werten am nächsten ist
        distance = abs(center - current[0]) / 100 + abs(width - current[1])

        options.append((-score, distance, center, width, counts))

    options.sort(key=lambda option: option[:2])

    print(f"\nTempo: exact hits out of {len(items)} beats")
    print(
        f"  now      center {current[0]:>5g}  width {current[1]:<4g} ->  "
        f"{now_counts['exact']}   (half {now_counts['half']}, "
        f"double {now_counts['double']}, "
        f"other {now_counts['wrong'] + now_counts['close']})"
    )

    for _, _, center, width, counts in options[:3]:
        print(
            f"  better   center {center:>5g}  width {width:<4g} ->  "
            f"{counts['exact']}   (half {counts['half']}, "
            f"double {counts['double']}, "
            f"other {counts['wrong'] + counts['close']})"
        )

    best = options[0]

    return [
        f"ANALYSIS_PRIOR_CENTER = {best[2]}",
        f"ANALYSIS_PRIOR_WIDTH = {best[3]}",
    ]


def calibrate_key(items, settings):
    current = (
        settings["profile"], settings["bass_weight"],
        settings["minor_bias"], settings["hpss"],
    )
    now_score, now_counts = key_trial(items, *current)

    options = []

    for profile, bass, minor, hpss in itertools.product(
        ("ks", "temperley", "both"),
        (0, 0.1, 0.25, 0.5),
        (-0.06, -0.03, 0, 0.03, 0.06, 0.1),
        (True, False),
    ):
        score, counts = key_trial(items, profile, bass, minor, hpss)

        distance = (
            (profile != current[0])
            + abs(bass - current[1])
            + abs(minor - current[2])
            + (hpss != current[3])
        )

        options.append((-score, distance, profile, bass, minor, hpss, counts))

    options.sort(key=lambda option: option[:2])

    def describe(profile, bass, minor, hpss):
        return f"{profile:<9} bass {bass:<4g} minor {minor:<5g} hpss {str(hpss):<5}"

    print(f"\nKey: weighted score (1.00 = all exact) over {len(items)} beats")
    print(
        f"  now      {describe(*current)} ->  {now_score:.2f}   "
        f"(exact {now_counts['exact']}, relative {now_counts['relative']}, "
        f"wrong {now_counts['wrong']})"
    )

    for score, _, profile, bass, minor, hpss, counts in options[:3]:
        print(
            f"  better   {describe(profile, bass, minor, hpss)} ->  {-score:.2f}   "
            f"(exact {counts['exact']}, relative {counts['relative']}, "
            f"wrong {counts['wrong']})"
        )

    best = options[0]

    return [
        f'ANALYSIS_KEY_PROFILE = "{best[2]}"',
        f"ANALYSIS_BASS_WEIGHT = {best[3]:g}",
        f"ANALYSIS_MINOR_BIAS = {best[4]:g}",
        f"ANALYSIS_HPSS = {best[5]}",
    ]


def calibrate(items, settings):
    labeled = []

    for item in items:
        if "features" in item:
            bpm, key, _, _ = read_label(item["path"])
            labeled.append((item["features"], bpm, key))

    bpm_items = [(f, bpm) for f, bpm, _ in labeled if bpm]
    key_items = [(f, key) for f, _, key in labeled if key]

    print("\n" + "=" * 60)
    print("CALIBRATION")
    print("=" * 60)
    print(f"Beats with BPM in the file name: {len(bpm_items)}")
    print(f"Beats with key in the file name: {len(key_items)}")

    if not bpm_items and not key_items:
        print(
            "\nNone of the file names contain BPM and key, so there is nothing "
            "to calibrate against.\nName some beats like  MyBeat 140 Fmin.mp3  "
            "and run this again."
        )
        return

    if len(bpm_items) < 15 or len(key_items) < 15:
        print(
            "\nWarning: with fewer than about 15 beats the result is only a "
            "hint.\nA few unusual beats can pull the values in the wrong direction."
        )

    lines = []

    if bpm_items:
        lines += calibrate_tempo(bpm_items, settings)

    if key_items:
        lines += calibrate_key(key_items, settings)

    print("\nTo use the best values, put these lines in config.py:\n")

    for line in lines:
        print(f"    {line}")

    print(
        "\nAt equal scores the values closest to your current settings are "
        "preferred,\nso nothing changes unless it actually pays off."
    )


# ============================================================
# Start
# ============================================================

def wait_for_enter(interactive):
    if interactive:
        input("\nPress Enter to close.")


def main():
    args = parse_arguments()
    interactive = not args.paths

    print("=" * 60)
    print("YT-VIDEO-MAKER  |  BPM and key analysis")
    print("=" * 60)

    ffmpeg, _ = find_ffmpeg()

    if ffmpeg is None:
        print(
            "\nFFmpeg was not found.\n"
            "Put ffmpeg.exe and ffprobe.exe next to this script."
        )
        wait_for_enter(interactive)
        return 1

    paths = collect_files(args.paths) if args.paths else choose_files_in_window()

    if not paths:
        print("\nCancelled: no beats selected.")
        wait_for_enter(interactive)
        return 1

    print(f"\n{len(paths)} file(s)\n")

    settings = apply_overrides(settings_from_config(), args)

    hpss_modes = (True, False) if args.calibrate else (settings["hpss"],)
    items = extract_all(ffmpeg, paths, settings, hpss_modes)

    if args.calibrate:
        calibrate(items, settings)
        wait_for_enter(interactive)
        return 0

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


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C.")