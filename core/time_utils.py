"""Time and BPM formatting, conversion between bars and seconds, step timing."""

import time
from contextlib import contextmanager
from typing import Iterator, List

from .config import BAR_OFFSET_SECONDS, BEATS_PER_BAR


class StepTimer:
    """Measures how long each step takes.

    Usage:
        timer = StepTimer()

        with timer.step("Thumbnail"):
            create_thumbnail(...)

        print(timer.summary())

    The total runs from the start of the first step to now.
    """

    def __init__(self):
        self.steps = []
        self.started = None

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        began = time.perf_counter()

        if self.started is None:
            self.started = began

        try:
            yield
        finally:
            self.steps.append((name, time.perf_counter() - began))

    def total(self) -> float:
        if self.started is None:
            return 0.0

        return time.perf_counter() - self.started

    def lines(self) -> List[str]:
        """One line per step, plus the total."""
        width = max((len(name) for name, _ in self.steps), default=0)

        lines = [
            f"{name.ljust(width)}   {format_duration(seconds)}"
            for name, seconds in self.steps
        ]

        lines.append(f"{'Total'.ljust(width)}   {format_duration(self.total())}")

        return lines

    def summary(self) -> str:
        return "\n".join(self.lines())


def format_duration(seconds: float) -> str:
    """Convert seconds to '12.3 s' or '2:05.3' (for 60 s and more)."""
    if seconds < 60:
        return f"{seconds:.1f} s"

    minutes = int(seconds // 60)

    return f"{minutes}:{seconds - minutes * 60:04.1f}"


def format_bpm(value: float) -> str:
    """140.0 -> '140', 113.3 -> '113.3'"""
    return f"{value:g}" if abs(value - round(value)) < 0.05 else f"{value:.1f}"


def format_time(seconds: float) -> str:
    """Convert seconds to 'm:ss.ss'."""
    minutes = int(seconds // 60)
    remaining = seconds % 60

    return f"{minutes}:{remaining:05.2f}"


def bar_to_seconds(bar: float, bpm: float) -> float:
    """Time at which a bar starts (bar 1 = start of the beat)."""
    seconds_per_bar = BEATS_PER_BAR * 60.0 / bpm

    return (bar - 1) * seconds_per_bar + BAR_OFFSET_SECONDS


def seconds_to_bar(seconds: float, bpm: float) -> float:
    """Inverse of bar_to_seconds (result may be fractional)."""
    seconds_per_bar = BEATS_PER_BAR * 60.0 / bpm

    return (seconds - BAR_OFFSET_SECONDS) / seconds_per_bar + 1