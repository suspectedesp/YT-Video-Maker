"""BPM- und Key-Schätzung aus Audiodateien (nur numpy).

Dieses Modul kennt keine Oberfläche. Es wird von analyze_beats.py benutzt
und kann später auch vom Hauptprogramm verwendet werden.

Tempo: Onset-Kurve -> Autokorrelation -> Kamm-Auswertung über viele Schläge,
       dazu ein weicher Prior, der Tempi im üblichen Bereich bevorzugt.
Key:   Chroma (Tonhöhenklassen) aus dem harmonischen Anteil des Spektrums,
       Tuning-Korrektur, Vergleich mit Tonart-Profilen, optional ein Bonus
       für den Grundton im Bass (808).

Beides sind Schätzungen. Das Tempo ist meist sehr genau, kann aber um eine
Oktave danebenliegen (70 statt 140). Beim Key werden Dur und die parallele
Moll-Tonart gern verwechselt. Darum liefert jedes Ergebnis auch Alternativen.
"""

import subprocess

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# ------------------------------------------------------------
# Tonart-Profile (Position 0 = Grundton)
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
# Standardwerte (alles per Parameter überschreibbar)
# ------------------------------------------------------------

DEFAULTS = {
    "sample_rate": 22050,
    "max_seconds": 240,        # länger wird nicht analysiert
    "bpm_min": 60.0,           # Suchbereich für das Tempo
    "bpm_max": 200.0,
    "prior_center": 130.0,     # Tempo, das der Prior bevorzugt
    "prior_width": 0.8,        # Breite in Oktaven (größer = schwächerer Prior)
    "profile": "ks",           # "ks", "temperley" oder "both"
    "bass_weight": 0.1,        # Bonus für den Grundton im Bass (0 = aus)
    "minor_bias": 0.05,        # fester Bonus für Moll
    "hpss": True,              # Schlagzeug vor der Key-Suche abschwächen
}


# ============================================================
# Audio lesen
# ============================================================

def decode_audio(ffmpeg, path, sample_rate, max_seconds=None):
    """Liest eine Audiodatei als Mono-Signal (float32)."""
    command = [ffmpeg, "-v", "error"]

    if max_seconds:
        command += ["-t", str(max_seconds)]

    command += [
        "-i", path,
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "f32le", "-",
    ]

    result = subprocess.run(command, capture_output=True)

    if result.returncode != 0 or not result.stdout:
        raise RuntimeError("Could not read the audio (is it a valid audio file?)")

    return np.frombuffer(result.stdout, dtype="<f4").astype(np.float32)


def stft_magnitude(y, n_fft, hop, chunk=256):
    """Betragsspektrogramm, Form (Frames, Frequenzen)."""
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
    """Wie stark setzen in jedem Zeitschritt neue Klänge ein?

    Gibt (kurve, frames_pro_sekunde) zurück.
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
    """Bewertet jedes Tempo: Wie gut wiederholt sich die Kurve im Schlagabstand?

    Für jedes Tempo wird die Autokorrelation an vielen Vielfachen des
    Schlagabstands gemittelt. Je mehr Schläge dabei zusammenpassen, desto
    genauer wird das Ergebnis.
    """
    n = len(envelope)
    x = envelope - envelope.mean()

    size = 1 << int(np.ceil(np.log2(2 * n)))
    spectrum = np.fft.rfft(x, size)
    ac = np.fft.irfft(spectrum * np.conj(spectrum), size)[:n]
    ac = ac / np.arange(n, 0, -1)          # Überlappung ausgleichen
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


def pick_tempo_candidates(grid, scores, center, width, count=3):
    """Wählt die besten, voneinander verschiedenen Tempi aus."""
    prior = np.exp(-0.5 * (np.log2(grid / center) / width) ** 2)
    weighted = np.maximum(scores, 0) * prior

    work = weighted.copy()
    candidates = []

    for _ in range(count):
        best = int(np.argmax(work))

        if work[best] <= 0:
            break

        candidates.append((round(float(grid[best]), 2), float(weighted[best])))

        # alles innerhalb von 4 % um den Treffer ausschließen
        work[np.abs(np.log(grid / grid[best])) < 0.04] = 0

    return candidates


def tempo_curve(y, sample_rate, bpm_min, bpm_max):
    """Rohe Tempo-Bewertung (aufwendig). Gibt (grid, scores) zurück."""
    envelope, fps = onset_envelope(y, sample_rate)

    if len(envelope) < 4 * fps:
        raise RuntimeError("The audio is too short to estimate the tempo.")

    return tempo_scores(envelope, fps, bpm_min, bpm_max)


def choose_tempo(grid, scores, prior_center, prior_width):
    """Wählt aus der Bewertung das Tempo und die Alternativen."""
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
    """Gleitender Median entlang einer Achse (ohne scipy)."""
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
    """Schwächt Schlagzeug ab (breite, kurze Ereignisse), behält Töne."""
    harmonic = median_filter(mag, time_size, axis=0)
    percussive = median_filter(mag, freq_size, axis=1)

    mask = harmonic ** 2 / (harmonic ** 2 + percussive ** 2 + 1e-12)

    return mag * mask


def estimate_tuning(mag, freqs):
    """Abweichung von der 440-Hz-Stimmung in Halbtönen (-0.5 bis 0.5)."""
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
    """Fasst das Spektrum auf die 12 Tonhöhenklassen zusammen."""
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
    """Ähnlichkeit (Pearson) mit dem Profil in allen 12 Verschiebungen."""
    c = chroma - chroma.mean()
    result = np.empty(12)

    for tonic in range(12):
        p = np.roll(profile, tonic)
        p = p - p.mean()
        result[tonic] = (c @ p) / (np.linalg.norm(c) * np.linalg.norm(p) + 1e-12)

    return result


def key_features(y, sample_rate, hpss=True):
    """Chroma-Merkmale (aufwendig). Gibt (chroma, bass, tuning) zurück."""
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


def choose_key(chroma, bass, profile="both", bass_weight=0.25, minor_bias=0.0):
    """Wählt die Tonart aus den Merkmalen.

    bass_weight: Bonus für Tonarten, deren Grundton im Bass stark vorkommt
    minor_bias:  fester Bonus für Moll (Beats stehen häufiger in Moll)
    """
    names = list(PROFILES) if profile == "both" else [profile]

    major = np.mean(
        [correlate_profile(chroma, PROFILES[name][0]) for name in names], axis=0
    )
    minor = np.mean(
        [correlate_profile(chroma, PROFILES[name][1]) for name in names], axis=0
    )

    bonus = bass_weight * bass / (bass.max() + 1e-12)

    # 0-11 Dur, 12-23 Moll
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
# Alles zusammen
# ============================================================
#
# Zwei Schritte, damit man die Einstellungen ausprobieren kann, ohne jedes
# Mal neu zu rechnen:
#   1. extract_features: der aufwendige Teil (einmal pro Datei)
#   2. analyze_features: Bewertung mit beliebigen Einstellungen (sofort)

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


def extract_features(ffmpeg, path, hpss_modes=(True,), **options):
    settings = {**DEFAULTS, **options}

    y = decode_audio(
        ffmpeg, path, settings["sample_rate"], settings["max_seconds"]
    )

    return features_from_audio(
        y, settings["sample_rate"],
        settings["bpm_min"], settings["bpm_max"], hpss_modes,
    )


def analyze_features(features, **options):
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


def analyze_audio(y, sample_rate, **options):
    settings = {**DEFAULTS, **options}

    features = features_from_audio(
        y, sample_rate, settings["bpm_min"], settings["bpm_max"],
        (settings["hpss"],),
    )

    return analyze_features(features, **options)


def analyze_file(ffmpeg, path, **options):
    settings = {**DEFAULTS, **options}

    features = extract_features(
        ffmpeg, path, (settings["hpss"],), **options
    )

    return analyze_features(features, **options)


# ============================================================
# Vergleich mit dem Dateinamen (Auswertung)
# ============================================================

FLAT_TO_SHARP = {
    "DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#",
    "CB": "B", "FB": "E", "E#": "F", "B#": "C",
}


def parse_key_label(text):
    """Liest Namen wie 'Fmin', 'F#m', 'Gbmaj', 'A minor' ein.

    Gibt (Grundton 0-11, 'min' oder 'maj') zurück, oder None.
    Ohne Zusatz gilt Dur, 'm' (klein geschrieben) steht für Moll.
    """
    import re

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


def key_to_tuple(label):
    """'F#min' (Ausgabe dieses Moduls) -> (6, 'min')."""
    return parse_key_label(label)


def compare_bpm(estimate, truth):
    """Bewertet eine Tempo-Schätzung.

    'exact'   innerhalb von 0.5 BPM
    'close'   innerhalb von 4 % (aber nicht exakt)
    'double'  doppelt so schnell (innerhalb 4 %)
    'half'    halb so schnell (innerhalb 4 %)
    'wrong'   sonst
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


# Gewichtung nach MIREX (bekannte Bewertung für Key-Erkennung)
KEY_SCORES = {"exact": 1.0, "fifth": 0.5, "relative": 0.3, "parallel": 0.2, "wrong": 0.0}


def compare_key(estimate, truth):
    """Bewertet eine Key-Schätzung. Beide als (Grundton, Modus)."""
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