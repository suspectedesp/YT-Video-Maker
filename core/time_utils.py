"""Time input, formatting and conversion between bars and seconds."""

from .config import BAR_OFFSET_SECONDS, BEATS_PER_BAR


def parse_time(time_string):
    """Convert '0:42' or '42' to seconds."""
    parts = time_string.strip().split(":")

    if len(parts) == 2:
        minutes = float(parts[0])
        seconds = float(parts[1])

        if seconds >= 60:
            raise ValueError("Seconds must be below 60.")

        return minutes * 60 + seconds

    if len(parts) == 1:
        return float(parts[0])

    raise ValueError("Use min:second format, for example 0:42")


def format_time(seconds):
    """Convert seconds to 'm:ss.ss'."""
    minutes = int(seconds // 60)
    remaining = seconds % 60

    return f"{minutes}:{remaining:05.2f}"


def bar_to_seconds(bar, bpm):
    """Time at which a bar starts (bar 1 = start of the beat)."""
    seconds_per_bar = BEATS_PER_BAR * 60.0 / bpm

    return (bar - 1) * seconds_per_bar + BAR_OFFSET_SECONDS


def seconds_to_bar(seconds, bpm):
    """Inverse of bar_to_seconds (result may be fractional)."""
    seconds_per_bar = BEATS_PER_BAR * 60.0 / bpm

    return (seconds - BAR_OFFSET_SECONDS) / seconds_per_bar + 1