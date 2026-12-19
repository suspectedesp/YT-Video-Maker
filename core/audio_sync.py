"""Automatisches Ausrichten: Findet heraus, wo der Beat im MKV-Ton zu hören ist.

Funktioniert nur, wenn
  - das MKV eine Tonspur hat,
  - der Ton nicht stumm ist und
  - der Beat darin wiederzuerkennen ist.

In allen anderen Fällen wird nichts ausgerichtet (find_alignment gibt dann
None und eine Erklärung zurück) und das Programm arbeitet wie gehabt.

Benötigt numpy (pip install numpy). Ohne numpy wird der Schritt übersprungen.
"""

import subprocess

from .config import (
    SYNC_MAX_SECOND_PEAK_RATIO,
    SYNC_MIN_CONFIDENCE,
    SYNC_SAMPLE_RATE,
    SYNC_SILENCE_RMS,
)

# Wie viel das Video-Ende / der Video-Anfang außerhalb liegen dürfen (Sekunden)
COVER_TOLERANCE = 0.05


def has_audio_stream(ffprobe, media_file):
    command = [
        ffprobe,
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=index",
        "-of", "csv=p=0",
        media_file,
    ]

    result = subprocess.run(command, capture_output=True, text=True)

    return result.returncode == 0 and bool(result.stdout.strip())


def read_audio(ffmpeg, media_file, np):
    """Liest den Ton als Mono-Signal mit niedriger Abtastrate."""
    command = [
        ffmpeg,
        "-v", "error",
        "-i", media_file,
        "-vn",
        "-ac", "1",
        "-ar", str(SYNC_SAMPLE_RATE),
        "-f", "f32le",
        "-",
    ]

    result = subprocess.run(command, capture_output=True)

    if result.returncode != 0:
        raise RuntimeError(f"Could not read the audio of:\n\n{media_file}")

    return np.frombuffer(result.stdout, dtype="<f4").astype(np.float64)


def cross_correlate(np, reference, query):
    """Sucht die Stelle in `reference`, an der `query` am besten passt.

    Gibt (position_in_samples, ähnlichkeit, zweitbeste_ähnlichkeit) zurück.
    Ähnlichkeit ist normiert (1.0 = identisch, unabhängig von der Lautstärke).
    """
    n_ref = len(reference)
    n_query = len(query)

    size = 1 << (n_ref + n_query).bit_length()

    spectrum = np.fft.rfft(reference, size) * np.conj(np.fft.rfft(query, size))
    corr = np.fft.irfft(spectrum, size)[: n_ref - n_query + 1]

    # Energie von `reference` in jedem Fenster der Länge n_query
    cumulative = np.concatenate(([0.0], np.cumsum(reference ** 2)))
    energy = cumulative[n_query:] - cumulative[:-n_query]

    query_norm = np.sqrt(np.sum(query ** 2))

    valid = energy > 1e-4 * energy.max() if energy.max() > 0 else energy > 0

    similarity = np.zeros_like(corr)
    similarity[valid] = corr[valid] / (query_norm * np.sqrt(energy[valid]))

    peak = int(np.argmax(similarity))

    # Zweitbeste Stelle suchen (nicht direkt neben dem besten Treffer)
    guard = int(0.25 * SYNC_SAMPLE_RATE)
    masked = similarity.copy()
    masked[max(0, peak - guard): peak + guard + 1] = 0

    return peak, float(similarity[peak]), float(masked.max())


def find_alignment(ffmpeg, ffprobe, mkv_file, audio_file):
    """Versucht herauszufinden, wie das MKV zum Beat passt.

    Gibt (offset, nachricht) zurück.

    offset = Zeitpunkt im BEAT (Sekunden), der dem Anfang des MKV entspricht.
             Kann negativ sein (MKV beginnt vor dem Beat).
             None = nichts gefunden, dann bitte "wie gehabt" weitermachen.
    """
    try:
        import numpy as np
    except ImportError:
        return None, (
            "numpy is not installed, so the audio cannot be compared "
            "(install it with:  pip install numpy)."
        )

    if not has_audio_stream(ffprobe, mkv_file):
        return None, "The MKV has no audio track."

    mkv_audio = read_audio(ffmpeg, mkv_file, np)

    if len(mkv_audio) < 2 * SYNC_SAMPLE_RATE:
        return None, "The MKV audio is too short to compare (under 2 seconds)."

    rms = float(np.sqrt(np.mean(mkv_audio ** 2)))

    if rms < SYNC_SILENCE_RMS:
        return None, "The MKV audio is silent."

    beat_audio = read_audio(ffmpeg, audio_file, np)

    # Das Kürzere wird im Längeren gesucht
    if len(mkv_audio) <= len(beat_audio):
        query, reference, sign = mkv_audio, beat_audio, 1
    else:
        query, reference, sign = beat_audio, mkv_audio, -1

    position, confidence, second = cross_correlate(np, reference, query)

    print(f"Audio match: {confidence:.2f} (next best place: {second:.2f})")

    if confidence < SYNC_MIN_CONFIDENCE:
        return None, (
            "The beat could not be recognized in the MKV audio "
            f"(match {confidence:.2f}, needed {SYNC_MIN_CONFIDENCE:.2f})."
        )

    if second > SYNC_MAX_SECOND_PEAK_RATIO * confidence:
        return None, (
            "The match is not clear: the audio fits at more than one place "
            "(for example because the beat repeats exactly)."
        )

    offset = sign * position / SYNC_SAMPLE_RATE

    return offset, f"Beat recognized in the MKV audio (match {confidence:.2f})."


def plan_synced_cut(offset, start_time, end_time, mkv_duration):
    """Prüft, ob das MKV den gewählten Beat-Ausschnitt abdeckt.

    Gibt (video_start, None) zurück, oder (None, Begründung).
    video_start = Zeitpunkt im MKV, an dem der Ausschnitt beginnt.
    """
    video_start = start_time - offset
    video_end = end_time - offset

    if video_start < -COVER_TOLERANCE or video_end > mkv_duration + COVER_TOLERANCE:
        return None, (
            "The MKV does not cover the selected bars: they would need "
            f"MKV time {video_start:.1f}s to {video_end:.1f}s, "
            f"but the MKV is {mkv_duration:.1f}s long."
        )

    return max(0.0, video_start), None