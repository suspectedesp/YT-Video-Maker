"""Calculations for the waveform and the bar selection (no window needed)."""

import math
from typing import TYPE_CHECKING, List, Tuple

from .bar_range import END_TOLERANCE_SECONDS
from .ffmpeg_tools import decode_audio
from .time_utils import seconds_to_bar

if TYPE_CHECKING:
    import numpy

# Enough for the outline, and fast to decode
PEAK_SAMPLE_RATE = 4000

# Smallest distance between two bar numbers
LABEL_PIXELS = 40


def compute_peaks(samples: "numpy.ndarray", buckets: int) -> List[float]:
    """Loudest value of every section, scaled so that the maximum is 1."""
    import numpy as np  # optional, the bar selection works without it

    count = min(buckets, len(samples))

    if count == 0:
        return []

    starts = np.arange(count) * len(samples) // count
    peaks = np.maximum.reduceat(np.abs(samples), starts)
    loudest = peaks.max()

    if loudest > 0:
        peaks = peaks / loudest

    return peaks.tolist()


def load_peaks(ffmpeg: str, audio_file: str, buckets: int = 2000) -> List[float]:
    """Raises ImportError without numpy, RuntimeError if there is no audio."""
    import numpy as np

    samples = decode_audio(
        ffmpeg, audio_file, PEAK_SAMPLE_RATE, np.float32,
        "Could not read the audio.",
    )

    return compute_peaks(samples, buckets)


def last_drag_bar(audio_duration: float, bpm: float) -> int:
    """Last full bar that read_bars accepts as the end."""
    return math.floor(
        seconds_to_bar(audio_duration + END_TOLERANCE_SECONDS, bpm)
    )


def drag_range(edge: str, bar: float, start: float, end: float,
               last_bar: int, step: float = 1.0) -> Tuple[float, float]:
    """New (start, end) after dragging to a bar.

    edge: "start" or "end" moves this edge, "move" moves everything (bar is
          the new start)
    step: 1 snaps to full bars, 0.25 to quarters
    """
    bar = round(bar / step) * step

    if edge == "start":
        return max(1, min(bar, end - step)), end

    if edge == "end":
        return start, max(start + step, min(bar, last_bar))

    length = end - start
    last_start = last_bar - length

    if last_start < 1:
        return start, end

    start = max(1, min(bar, last_start))

    return start, start + length


def label_step(pixels_per_bar: float) -> int:
    """Only every n-th bar gets a number, so that they do not overlap."""
    for step in (1, 2, 4, 8, 16, 32):
        if step * pixels_per_bar >= LABEL_PIXELS:
            return step

    return 64
