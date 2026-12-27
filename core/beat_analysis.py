"""Estimate BPM and key from audio files (numpy only, no user interface).

Tempo: onset curve -> autocorrelation -> comb scoring over many beats, plus a
       soft prior that prefers tempos in the usual range.
Key:   chroma (pitch classes) from the harmonic part of the spectrum, tuning
       correction, comparison with key profiles, optionally a bonus for the
       root note in the bass (808).

Both are estimates. The tempo is usually very precise but can be off by an
octave (70 instead of 140). For the key, major and its relative minor are
easily mixed up. That is why every result also contains alternatives.
"""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .ffmpeg_tools import decode_audio

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# ------------------------------------------------------------
# Key profiles (position 0 = root note)
# ------------------------------------------------------------

PROFILES = {
    "ks": (
        np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
                  2.52, 5.19, 2.39, 3.66, 2.29, 2.88]),
        np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
                  2.54, 4.75, 3.98, 2.69, 3.34, 3.17]),
    ),
    "temperley": (
        np.array([5.0, 2.0, 3.5, 2.0, 4.5, 4.0,
                  2.0, 4.5, 2.0, 3.5, 1.5, 4.0]),
        np.array([5.0, 2.0, 3.5, 4.5, 2.0, 4.0,
                  2.0, 4.5, 3.5, 2.0, 1.5, 4.0]),
    ),
}

# ------------------------------------------------------------
# Defaults (every value can be overridden with a parameter)
# ------------------------------------------------------------

DEFAULTS = {
    "sample_rate": 22050,
    "max_seconds": 240,        # only this much is analyzed
    "bpm_min": 60.0,           # search range for the tempo
    "bpm_max": 200.0,
    "prior_center": 130.0,     # tempo that the prior prefers
    "prior_width": 0.8,        # width in octaves (larger = weaker prior)
    "profile": "ks",           # "ks", "temperley" or "both"
    "bass_weight": 0.1,        # bonus for the root note in the bass (0 = off)
    "minor_bias": 0.05,        # fixed bonus for minor
    "hpss": True,              # reduce the drums before the key search
}


# ============================================================
# Spectrum
# ============================================================

def stft_magnitude(y, n_fft, hop, chunk=256):
    """Magnitude spectrogram, shape (frames, frequencies)."""
    pad = n_fft // 2
    y = np.pad(y, (pad, pad), mode="reflect")

    windows = sliding_window_view(y, n_fft)[::hop]
    window = np.hanning(n_fft).astype(np.float32)

    out = np.empty((windows.shape[0], n_fft // 2 + 1), dtype=np.float32)

    for start in range(0, windows.shape[0], chunk):
        block = windows[start:start + chunk] * window
        out[start:start + chunk] = np.abs(np.fft.rfft(block, axis=1))

    return out


# ============================================================
# Tempo
# ============================================================

def onset_envelope(y, sample_rate, n_fft=2048, hop=512, n_bands=32):
    """How strongly do new sounds start in each time step?

    Returns (curve, frames_per_second).
    """
    mag = stft_magnitude(y, n_fft, hop)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)

    edges = np.geomspace(40, min(10000, 0.45 * sample_rate), n_bands + 1)
    index = np.searchsorted(freqs, edges)

    bands = np.empty((mag.shape[0], n_bands), dtype=np.float32)

    for band in range(n_bands):
        low = index[band]
        high = max(index[band + 1], low + 1)
        bands[:, band] = mag[:, low:high].sum(axis=1)

    bands /= bands.max() + 1e-9
    log_bands = np.log1p(1000.0 * bands)

    flux = np.diff(log_bands, axis=0, prepend=log_bands[:1])
    envelope = np.maximum(flux, 0).sum(axis=1)

    return envelope, sample_rate / hop


def tempo_scores(envelope, fps, bpm_min, bpm_max, step=0.05, max_lag_seconds=30):
    """Score every tempo: how well does the curve repeat at the beat interval?

    For each tempo the autocorrelation is averaged at many multiples of the
    beat interval. The more beats fit together, the more precise the result.

    Returns (grid, scores).
    """
    n = len(envelope)
    x = envelope - envelope.mean()

    size = 1 << int(np.ceil(np.log2(2 * n)))
    spectrum = np.fft.rfft(x, size)
    ac = np.fft.irfft(spectrum * np.conj(spectrum), size)[:n]
    ac = ac / np.arange(n, 0, -1)          # compensate for the overlap
    ac = ac / (ac[0] + 1e-12)

    grid = np.arange(bpm_min, bpm_max + step, step)
    positions = np.arange(n)
    max_lag = min(max_lag_seconds * fps, n * 0.5)

    scores = np.empty(len(grid))

    for i, bpm in enumerate(grid):
        period = fps * 60.0 / bpm
        count = max(1, int(max_lag / period))
        lags = period * np.arange(1, count + 1)
        scores[i] = np.interp(lags, positions, ac).mean()

    return grid, scores


def pick_tempo_candidates(grid: np.ndarray, scores: np.ndarray, center: float,
                          width: float, count: int = 3) -> List[Tuple[float, float]]:
    """Pick the best tempos that differ from each other.

    Returns a list of (bpm, score), best first.
    """
    prior = np.exp(-0.5 * (np.log2(grid / center) / width) ** 2)
    weighted = np.maximum(scores, 0) * prior

    work = weighted.copy()
    candidates = []

    for _ in range(count):
        best = int(np.argmax(work))

        if work[best] <= 0:
            break

        candidates.append((round(float(grid[best]), 2), float(weighted[best])))

        # Exclude everything within 4% of the hit
        work[np.abs(np.log(grid / grid[best])) < 0.04] = 0

    return candidates


def tempo_curve(y, sample_rate, bpm_min, bpm_max):
    """Raw tempo scores (expensive). Returns (grid, scores)."""
    envelope, fps = onset_envelope(y, sample_rate)

    if len(envelope) < 4 * fps:
        raise RuntimeError("The audio is too short to estimate the tempo.")

    return tempo_scores(envelope, fps, bpm_min, bpm_max)


def choose_tempo(grid: np.ndarray, scores: np.ndarray, prior_center: float,
                 prior_width: float) -> Dict[str, Any]:
    """Choose the tempo and the alternatives from the scores."""
    candidates = pick_tempo_candidates(grid, scores, prior_center, prior_width)

    if not candidates:
        raise RuntimeError("No tempo could be found.")

    best, best_score = candidates[0]
    second_score = candidates[1][1] if len(candidates) > 1 else 0.0

    return {
        "bpm": best,
        "bpm_rounded": int(round(best)),
        "bpm_candidates": [bpm for bpm, _ in candidates],
        "bpm_confidence": float(
            (best_score - second_score) / (best_score + 1e-12)
        ),
    }


# ============================================================
# Key
# ============================================================

def median_filter(array, size, axis):
    """Moving median along one axis (without scipy)."""
    half = size // 2
    pad = [(0, 0), (0, 0)]
    pad[axis] = (half, half)
    padded = np.pad(array, pad, mode="edge")

    out = np.empty_like(array)
    other = 1 - axis
    chunk = 128

    for start in range(0, array.shape[other], chunk):
        stop = min(start + chunk, array.shape[other])

        if axis == 0:
            part = padded[:, start:stop]
            windows = sliding_window_view(part, size, axis=0)
        else:
            part = padded[start:stop, :]
            windows = sliding_window_view(part, size, axis=1)

        median = np.median(windows, axis=-1)

        if axis == 0:
            out[:, start:stop] = median
        else:
            out[start:stop, :] = median

    return out


def harmonic_part(mag, time_size=9, freq_size=17):
    """Reduce drums (short events across many frequencies), keep tones."""
    harmonic = median_filter(mag, time_size, axis=0)
    percussive = median_filter(mag, freq_size, axis=1)

    mask = harmonic ** 2 / (harmonic ** 2 + percussive ** 2 + 1e-12)

    return mag * mask


def estimate_tuning(mag, freqs):
    """Deviation from the 440 Hz tuning in semitones (-0.5 to 0.5)."""
    average = mag.mean(axis=0)

    inside = (freqs >= 80) & (freqs <= 1500)
    index = np.where(inside)[0]
    index = index[(index > 0) & (index < len(average) - 1)]

    left, middle, right = average[index - 1], average[index], average[index + 1]
    is_peak = (middle > left) & (middle >= right) & (
        middle > 3 * np.median(average[inside])
    )

    peaks = index[is_peak]

    if len(peaks) == 0:
        return 0.0

    a, b, c = average[peaks - 1], average[peaks], average[peaks + 1]
    shift = 0.5 * (a - c) / (a - 2 * b + c + 1e-12)

    bin_width = freqs[1] - freqs[0]
    peak_freqs = freqs[peaks] + shift * bin_width

    midi = 69 + 12 * np.log2(peak_freqs / 440.0)
    offset = midi - np.round(midi)

    angle = 2 * np.pi * offset
    weights = average[peaks]

    mean_angle = np.arctan2(
        (weights * np.sin(angle)).sum(), (weights * np.cos(angle)).sum()
    )

    return float(mean_angle / (2 * np.pi))


def chroma_vector(mag, freqs, low, high, tuning):
    """Combine the spectrum into the 12 pitch classes."""
    selected = (freqs >= low) & (freqs <= high)

    midi = 69 + 12 * np.log2(freqs[selected] / 440.0) - tuning
    nearest = np.round(midi)
    distance = np.abs(midi - nearest)

    weight = np.clip(1.0 - 2.0 * distance, 0.0, 1.0)
    pitch_class = (nearest.astype(int) % 12)

    values = np.sqrt(mag[:, selected]).sum(axis=0) * weight

    chroma = np.zeros(12)
    np.add.at(chroma, pitch_class, values)

    return chroma


def correlate_profile(chroma, profile):
    """Similarity (Pearson) with the profile in all 12 transpositions."""
    c = chroma - chroma.mean()
    result = np.empty(12)

    for tonic in range(12):
        p = np.roll(profile, tonic)
        p = p - p.mean()
        result[tonic] = (c @ p) / (np.linalg.norm(c) * np.linalg.norm(p) + 1e-12)

    return result


def key_features(y, sample_rate, hpss=True):
    """Chroma features (expensive). Returns (chroma, bass, tuning)."""
    n_fft, hop = 8192, 4096

    mag = stft_magnitude(y, n_fft, hop)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)

    keep = freqs <= 4000
    mag = mag[:, keep]
    freqs = freqs[keep]

    if hpss:
        mag = harmonic_part(mag)

    tuning = estimate_tuning(mag, freqs)

    chroma = chroma_vector(mag, freqs, 65, 2000, tuning)
    bass = chroma_vector(mag, freqs, 65, 260, tuning)

    return chroma, bass, tuning


def choose_key(chroma: np.ndarray, bass: np.ndarray, profile: str = "both",
               bass_weight: float = 0.25, minor_bias: float = 0.0) -> Dict[str, Any]:
    """Choose the key from the features.

    bass_weight: bonus for keys whose root note is strong in the bass
    minor_bias:  fixed bonus for minor (beats are more often in minor)
    """
    names = list(PROFILES) if profile == "both" else [profile]

    major = np.mean(
        [correlate_profile(chroma, PROFILES[name][0]) for name in names], axis=0
    )
    minor = np.mean(
        [correlate_profile(chroma, PROFILES[name][1]) for name in names], axis=0
    )

    bonus = bass_weight * bass / (bass.max() + 1e-12)

    # 0-11 major, 12-23 minor
    scores = np.concatenate([major + bonus, minor + bonus + minor_bias])

    order = np.argsort(scores)[::-1]

    def label(i):
        return NOTE_NAMES[i % 12] + ("maj" if i < 12 else "min")

    return {
        "key": label(order[0]),
        "key_candidates": [label(i) for i in order[:3]],
        "key_confidence": float(scores[order[0]] - scores[order[1]]),
    }


# ============================================================
# Everything together
# ============================================================
#
# Two steps, so that settings can be tried out without recalculating
# everything each time:
#   1. extract_features: the expensive part (once per file)
#   2. analyze_features: scoring with any settings (instant)

def features_from_audio(y, sample_rate, bpm_min, bpm_max, hpss_modes=(True,)):
    if float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) < 1e-4:
        raise RuntimeError("The audio is silent.")

    grid, scores = tempo_curve(y, sample_rate, bpm_min, bpm_max)

    key = {}
    for mode in hpss_modes:
        chroma, bass, tuning = key_features(y, sample_rate, mode)
        key[mode] = (chroma, bass, tuning)

    return {
        "seconds": len(y) / sample_rate,
        "grid": grid,
        "scores": scores,
        "key": key,
    }


def extract_features(ffmpeg: str, path: str, hpss_modes: Sequence[bool] = (True,),
                     **options: Any) -> Dict[str, Any]:
    settings = {**DEFAULTS, **options}

    y = decode_audio(
        ffmpeg, path, settings["sample_rate"], np.float32,
        "Could not read the audio (is it a valid audio file?)",
        max_seconds=settings["max_seconds"],
    )

    return features_from_audio(
        y, settings["sample_rate"],
        settings["bpm_min"], settings["bpm_max"], hpss_modes,
    )


def analyze_features(features: Dict[str, Any], **options: Any) -> Dict[str, Any]:
    settings = {**DEFAULTS, **options}

    result = choose_tempo(
        features["grid"], features["scores"],
        settings["prior_center"], settings["prior_width"],
    )

    mode = settings["hpss"]

    if mode not in features["key"]:
        raise ValueError("The features were not computed for this hpss setting.")

    chroma, bass, tuning = features["key"][mode]

    result.update(
        choose_key(
            chroma, bass,
            settings["profile"], settings["bass_weight"], settings["minor_bias"],
        )
    )
    result["tuning"] = tuning
    result["seconds"] = features["seconds"]

    return result


def analyze_file(ffmpeg: str, path: str, **options: Any) -> Dict[str, Any]:
    settings = {**DEFAULTS, **options}

    features = extract_features(
        ffmpeg, path, (settings["hpss"],), **options
    )

    return analyze_features(features, **options)


# ============================================================
# Comparison with the file name
# ============================================================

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


def compare_bpm(estimate: float, truth: float) -> str:
    """Rate a tempo estimate.

    'exact'   within 0.5 BPM
    'close'   within 4% (but not exact)
    'double'  twice as fast (within 4%)
    'half'    half as fast (within 4%)
    'wrong'   everything else
    """
    if abs(estimate - truth) <= 0.5:
        return "exact"

    if abs(estimate - truth) <= 0.04 * truth:
        return "close"

    if abs(estimate - 2 * truth) <= 0.04 * 2 * truth:
        return "double"

    if abs(estimate - truth / 2) <= 0.04 * truth / 2:
        return "half"

    return "wrong"


# Weights from MIREX (common benchmark for key detection)
KEY_SCORES = {"exact": 1.0, "fifth": 0.5, "relative": 0.3, "parallel": 0.2, "wrong": 0.0}


def compare_key(estimate: Tuple[int, str], truth: Tuple[int, str]) -> str:
    """Rate a key estimate. Both as (root note, mode)."""
    est_tonic, est_mode = estimate
    true_tonic, true_mode = truth

    if estimate == truth:
        return "exact"

    if est_mode == true_mode and (est_tonic - true_tonic) % 12 in (5, 7):
        return "fifth"

    if true_mode == "min" and est_mode == "maj" and (est_tonic - true_tonic) % 12 == 3:
        return "relative"

    if true_mode == "maj" and est_mode == "min" and (true_tonic - est_tonic) % 12 == 3:
        return "relative"

    if est_tonic == true_tonic and est_mode != true_mode:
        return "parallel"

    return "wrong"