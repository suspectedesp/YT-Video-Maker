"""Find the analysis settings that fit your own beats (--calibrate)."""

import itertools
from collections import Counter
from typing import Any, Dict, List, Tuple

from .beat_analysis import (
    KEY_SCORES,
    choose_key,
    choose_tempo,
    compare_bpm,
    compare_key,
    parse_key_label,
)


def tempo_trial(items, center, width):
    """Result for one tempo prior: (score, counts)."""
    counts = Counter(
        compare_bpm(choose_tempo(f["grid"], f["scores"], center, width)["bpm"], bpm)
        for f, bpm in items
    )

    return counts["exact"] + 0.5 * counts["close"], counts


def key_trial(items, profile, bass_weight, minor_bias, hpss):
    """Result for one set of key settings: (weighted score, counts)."""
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

        # At equal scores the values closest to the current ones win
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


def calibrate(labeled: List[Tuple], settings: Dict[str, Any]) -> None:
    """Print the settings that fit the labeled beats best.

    labeled: list of (features, bpm, key); bpm and key come from the file
             name and are None if it does not contain them.
    """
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
