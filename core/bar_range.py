"""Check the entered bars and convert them to seconds (no window needed)."""

import math
from typing import Dict, Optional

from . import config
from .config import SHORTS_MAX_SECONDS
from .time_utils import bar_to_seconds, format_time, seconds_to_bar

# Tolerance in case rounding pushes the end bar slightly past the end of the beat
END_TOLERANCE_SECONDS = 0.25


def fmt(value: float) -> str:
    """9.0 -> '9', 9.5 -> '9.5'"""
    return f"{value:g}"


def default_end_bar(max_bar: float) -> int:
    """Suggested end bar. max_bar is the bar at which the beat ends."""
    return 9 if max_bar >= 9 else max(2, int(max_bar))


def read_number(text: str, error_message: str) -> float:
    """Accepts a decimal comma. Raises ValueError(error_message)."""
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError(error_message) from error

    # float() also accepts "nan" and "inf"
    if not math.isfinite(value):
        raise ValueError(error_message)

    return value


def read_bars(start_text: str, end_text: str, bpm: float,
              audio_duration: float) -> Dict[str, float]:
    """Read start/end bar, apply lead-in/out and convert to seconds.

    Returns a dict:
      chorus_bar:     the entered start bar
      start_bar:      bar where the cut actually starts
                      (chorus_bar minus LEAD_IN_BARS, at least 1)
      chorus_end_bar: the entered end bar
      end_bar:        bar where the cut actually ends
                      (chorus_end_bar plus LEAD_OUT_BARS, at most the end of the beat)
    """
    chorus_bar = read_number(
        start_text, "Start bar must be a number, for example 9."
    )

    chorus_end_bar = read_number(
        end_text, "End bar must be a number, for example 17."
    )

    if chorus_bar < 1:
        raise ValueError("Bars start at 1.")

    if chorus_end_bar <= chorus_bar:
        raise ValueError("The end bar must be after the start bar.")

    max_bar = seconds_to_bar(audio_duration, bpm)

    # The entered values must lie within the beat...
    entered_start_time = bar_to_seconds(chorus_bar, bpm)
    entered_end_time = bar_to_seconds(chorus_end_bar, bpm)

    if entered_start_time >= audio_duration:
        raise ValueError(
            "The start bar is after the end of the beat "
            f"(the beat ends at bar {fmt(round(max_bar, 1))})."
        )

    if entered_end_time > audio_duration + END_TOLERANCE_SECONDS:
        raise ValueError(
            "The end bar is after the end of the beat "
            f"(the beat ends at bar {fmt(round(max_bar, 1))})."
        )

    # ...while lead-in/out are clamped if needed.
    start_bar = max(1.0, chorus_bar - config.LEAD_IN_BARS)
    start_time = max(0.0, bar_to_seconds(start_bar, bpm))

    end_bar = chorus_end_bar + config.LEAD_OUT_BARS
    end_time = bar_to_seconds(end_bar, bpm)

    if end_time > audio_duration:
        if end_time > audio_duration + END_TOLERANCE_SECONDS:
            end_bar = max_bar

        end_time = audio_duration

    return {
        "chorus_bar": chorus_bar,
        "start_bar": start_bar,
        "chorus_end_bar": chorus_end_bar,
        "end_bar": end_bar,
        "start_time": start_time,
        "end_time": end_time,
    }


def length_warning(bars: Dict[str, float]) -> Optional[str]:
    """Text if YouTube would not accept the cut as a Short, otherwise None."""
    # Rounded, so that exactly the limit never counts as too long
    if round(bars["end_time"] - bars["start_time"], 3) <= SHORTS_MAX_SECONDS:
        return None

    return (
        f"Longer than {SHORTS_MAX_SECONDS / 60:g} minutes: "
        "YouTube will not treat this video as a Short."
    )


def describe_bars(bars: Dict[str, float]) -> str:
    """Times and length of the cut. bars is the result of read_bars."""
    start_bar = bars["start_bar"]
    end_bar = bars["end_bar"]
    lead_in = bars["chorus_bar"] - start_bar
    lead_out = end_bar - bars["chorus_end_bar"]

    text = (
        f"Bar {fmt(round(start_bar, 2))} = {format_time(bars['start_time'])}   ->   "
        f"Bar {fmt(round(end_bar, 2))} = {format_time(bars['end_time'])}\n"
        f"Length: {format_time(bars['end_time'] - bars['start_time'])}  "
        f"({fmt(round(end_bar - start_bar, 2))} bars)"
    )

    if config.LEAD_IN_BARS:
        text += (
            f"\nChorus starts at bar {fmt(bars['chorus_bar'])}, "
            f"Short starts {fmt(lead_in)} bar(s) earlier"
        )

        if lead_in < config.LEAD_IN_BARS:
            text += " (limited by the start of the beat)"

    if config.LEAD_OUT_BARS:
        text += (
            f"\nChorus ends at bar {fmt(bars['chorus_end_bar'])}, "
            f"Short ends {fmt(round(lead_out, 2))} bar(s) later"
        )

        if lead_out < config.LEAD_OUT_BARS - 0.01:
            text += " (limited by the end of the beat)"

    return text
