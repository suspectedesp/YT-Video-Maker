"""Auto-sync: find where the beat is audible in the MKV audio.

Only works if
  - the MKV has an audio track,
  - the audio is not silent, and
  - the beat is recognizable in it.

In all other cases nothing is aligned (find_alignment returns an empty
list and an explanation) and the program carries on as before.

Requires numpy (pip install numpy). Without numpy this step is skipped.
"""

import subprocess
from typing import List, Optional, Tuple

from .config import (
    SYNC_AMBIGUOUS_RATIO,
    SYNC_ASSUME_RECORDING_STARTS,
    SYNC_MAX_VARIANTS,
    SYNC_MIN_CONFIDENCE,
    SYNC_SAMPLE_RATE,
    SYNC_SILENCE_RMS,
)
from .ffmpeg_tools import NO_WINDOW, decode_audio

# How far the video start/end may lie outside the MKV (seconds)
COVER_TOLERANCE = 0.05

# Part of the shorter file that must lie inside the longer one (0-1). The rest
# may be silence before the beat starts or after it ends.
MIN_OVERLAP = 0.5


def has_audio_stream(ffprobe: str, media_file: str) -> bool:
    command = [
        ffprobe,
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=index",
        "-of", "csv=p=0",
        media_file,
    ]

    result = subprocess.run(
        command, capture_output=True, text=True, creationflags=NO_WINDOW,
    )

    return result.returncode == 0 and bool(result.stdout.strip())


def read_audio(ffmpeg, media_file, np):
    return decode_audio(
        ffmpeg, media_file, SYNC_SAMPLE_RATE, np.float64,
        f"Could not read the audio of:\n\n{media_file}",
        allow_empty=True,  # reported as "too short" later
    )


def cross_correlate(np, reference, query, max_peaks=12):
    """Find the positions in `reference` where `query` fits best.

    Returns a list of (position_in_samples, similarity), best first.
    `query` may stick out on both sides, so a position can be negative. At
    least MIN_OVERLAP of it must lie inside `reference`.
    Similarity is normalized (1.0 = identical, independent of volume) and
    only looks at the part where both overlap.
    Hits close together count only once.
    """
    n_ref = len(reference)
    n_query = len(query)

    size = 1 << (n_ref + n_query).bit_length()

    spectrum = np.fft.rfft(reference, size) * np.conj(np.fft.rfft(query, size))
    corr = np.fft.irfft(spectrum, size)

    min_overlap = max(1, int(MIN_OVERLAP * n_query))
    positions = np.arange(min_overlap - n_query, n_ref - min_overlap + 1)
    corr = corr[positions % size]  # negative positions are at the end

    def overlap_energy(signal, start):
        """Energy of `signal` in the overlapping part, for every position."""
        cumulative = np.concatenate(([0.0], np.cumsum(signal ** 2)))
        first = np.clip(start, 0, len(signal))
        last = np.clip(start + (n_query if signal is reference else n_ref),
                       0, len(signal))

        return cumulative[last] - cumulative[first]

    ref_energy = overlap_energy(reference, positions)
    query_energy = overlap_energy(query, -positions)

    valid = (
        (ref_energy > 1e-4 * ref_energy.max())
        & (query_energy > 1e-4 * query_energy.max())
    )

    similarity = np.zeros_like(corr)
    similarity[valid] = corr[valid] / np.sqrt(
        ref_energy[valid] * query_energy[valid]
    )

    guard = int(0.25 * SYNC_SAMPLE_RATE)
    peaks = []

    for _ in range(max_peaks):
        peak = int(np.argmax(similarity))
        value = float(similarity[peak])

        if value <= 0:
            break

        peaks.append((int(positions[peak]), value))
        similarity[max(0, peak - guard): peak + guard + 1] = 0

    return peaks


def find_alignment(ffmpeg: str, ffprobe: str, mkv_file: str,
                   audio_file: str) -> Tuple[List[float], str]:
    """Try to find out how the MKV fits the beat.

    Returns (offsets, message).

    offsets = list of possible times in the BEAT (seconds) that correspond
              to the start of the MKV, most likely first. Negative means
              the MKV starts before the beat.
              Multiple entries occur when the beat repeats (loop): the
              audio then fits equally well at several positions.
              Empty list = nothing found, carry on as before.
    """
    try:
        import numpy as np
    except ImportError:
        return [], (
            "numpy is not installed, so the audio cannot be compared "
            "(install it with:  pip install numpy)."
        )

    if not has_audio_stream(ffprobe, mkv_file):
        return [], "The MKV has no audio track."

    mkv_audio = read_audio(ffmpeg, mkv_file, np)

    if len(mkv_audio) < 2 * SYNC_SAMPLE_RATE:
        return [], "The MKV audio is too short to compare (under 2 seconds)."

    rms = float(np.sqrt(np.mean(mkv_audio ** 2)))

    if rms < SYNC_SILENCE_RMS:
        return [], "The MKV audio is silent."

    beat_audio = read_audio(ffmpeg, audio_file, np)

    # The shorter signal is searched within the longer one
    if len(mkv_audio) <= len(beat_audio):
        query, reference, sign = mkv_audio, beat_audio, 1
    else:
        query, reference, sign = beat_audio, mkv_audio, -1

    peaks = cross_correlate(np, reference, query)

    if not peaks:
        return [], "The beat could not be recognized in the MKV audio."

    best = peaks[0][1]

    print(f"Audio match: {best:.2f}")

    if best < SYNC_MIN_CONFIDENCE:
        return [], (
            "The beat could not be recognized in the MKV audio "
            f"(match {best:.2f}, needed {SYNC_MIN_CONFIDENCE:.2f})."
        )

    # All positions that fit (almost) as well as the best one
    candidates = [
        (position, value) for position, value in peaks
        if value >= SYNC_AMBIGUOUS_RATIO * best
    ]

    offsets = [sign * position / SYNC_SAMPLE_RATE for position, _ in candidates]

    for offset, (_, value) in zip(offsets, candidates):
        print(f"  possible alignment: beat time {offset:+.2f}s  (match {value:.2f})")

    if len(offsets) == 1:
        return offsets, f"Beat recognized in the MKV audio (match {best:.2f})."

    return offsets, (
        f"Beat recognized, but it repeats: {len(offsets)} positions fit equally well."
    )


def plan_synced_cut(
    offset: float, start_time: float, end_time: float, mkv_duration: float,
) -> Tuple[Optional[float], Optional[str]]:
    """Check whether the MKV covers the chosen beat section.

    Returns (video_start, None), or (None, reason).
    video_start = time in the MKV at which the section begins.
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


def choose_cuts(
    offsets: List[float], start_time: float, end_time: float,
    mkv_duration: float,
) -> Tuple[List[Tuple[float, float]], Optional[str]]:
    """Pick the possible positions where the MKV covers the bars.

    Returns (list, problem). The list holds (offset, video_start), most
    likely first, at most SYNC_MAX_VARIANTS entries.

    With several equally good positions (loop) the audio can't decide,
    so SYNC_ASSUME_RECORDING_STARTS is used to guess:
      "bars": recording starts where the chosen bars start
              (smallest video_start)
      "beat": recording starts where the beat starts
              (smallest offset)
    """
    valid = []
    problems = []

    for offset in offsets:
        video_start, problem = plan_synced_cut(
            offset, start_time, end_time, mkv_duration
        )

        if video_start is None:
            problems.append(problem)
        else:
            valid.append((offset, video_start))

    if not valid:
        return [], problems[0] if problems else "No usable alignment found."

    if SYNC_ASSUME_RECORDING_STARTS == "beat":
        valid.sort(key=lambda item: abs(item[0]))
    else:
        valid.sort(key=lambda item: item[1])

    return valid[:SYNC_MAX_VARIANTS], None