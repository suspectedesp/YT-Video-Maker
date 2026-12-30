"""Waveform with bar lines, the Short is selected by dragging."""

import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from . import theme
from .time_utils import bar_to_seconds, seconds_to_bar
from .waveform import drag_range, label_step, last_drag_bar

HEIGHT = 120
LABEL_HEIGHT = 18

# How close to an edge the pointer has to be
GRAB_PIXELS = 8

FINE_STEP = 0.25
SHIFT_MASK = 0x0001


class WaveformView(ctk.CTkFrame):
    """on_change(start, end) gets the dragged bars, without lead-in/out.

    Dragging does not change the selection by itself: the owner checks the
    bars and calls set_range.
    """

    def __init__(self, parent, on_change: Callable[[float, float], None]):
        super().__init__(parent, fg_color="transparent")

        self.on_change = on_change
        self.audio_duration = 0.0
        self.bpm: Optional[float] = None
        self.peaks: List[float] = []
        self.columns: List[float] = []   # one peak per pixel
        self.bars: Optional[Dict[str, float]] = None
        self.message = ""

        # While dragging: edge, distance pointer - start, range at the start
        self.drag: Optional[Tuple[str, float, float, float]] = None

        self.canvas = tk.Canvas(
            self, bg=theme.FIELD, highlightthickness=0, width=1, height=1,
        )
        self.canvas.pack(fill="x")

        self.canvas.bind("<Configure>", lambda event: self.redraw())
        self.canvas.bind("<Motion>", self.update_cursor)
        self.canvas.bind("<Button-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.continue_drag)
        self.canvas.bind("<ButtonRelease-1>", self.end_drag)

        self.redraw()

    # --------------------------------------------------------
    # Content
    # --------------------------------------------------------

    def set_beat(self, audio_duration: float, bpm: Optional[float]) -> None:
        """bpm is None as long as it is not valid."""
        if (audio_duration, bpm) != (self.audio_duration, self.bpm):
            self.audio_duration = audio_duration
            self.bpm = bpm
            self.redraw()

    def set_peaks(self, peaks: List[float], message: str = "") -> None:
        """message is shown instead of a missing waveform."""
        self.peaks = peaks
        self.message = message
        self.redraw()

    def set_range(self, bars: Optional[Dict[str, float]]) -> None:
        """Show the result of read_bars, None if it is not valid."""
        self.bars = bars
        self.draw_selection()

    # --------------------------------------------------------
    # Positions
    # --------------------------------------------------------

    def scaling(self) -> float:
        return ctk.ScalingTracker.get_widget_scaling(self)

    def x_at(self, seconds: float) -> float:
        """The x axis is the time, so BAR_OFFSET_SECONDS is respected."""
        return seconds / self.audio_duration * self.canvas.winfo_width()

    def bar_at(self, x: float) -> float:
        seconds = x / self.canvas.winfo_width() * self.audio_duration

        return seconds_to_bar(seconds, self.bpm)

    def selection_x(self) -> Tuple[float, float]:
        """The entered bars, these edges can be dragged."""
        return (
            self.x_at(bar_to_seconds(self.bars["chorus_bar"], self.bpm)),
            self.x_at(min(
                bar_to_seconds(self.bars["chorus_end_bar"], self.bpm),
                self.audio_duration,
            )),
        )

    # --------------------------------------------------------
    # Drawing
    # --------------------------------------------------------

    def redraw(self) -> None:
        """Draw everything. Dragging only needs draw_selection."""
        canvas = self.canvas
        scaling = self.scaling()

        # A tk.Canvas does not follow the Windows scaling by itself
        height = round(HEIGHT * scaling)

        if int(canvas.cget("height")) != height:
            canvas.configure(height=height)

        canvas.delete("all")
        width = canvas.winfo_width()

        if width <= 1 or self.audio_duration <= 0:
            return

        self.columns = self.peaks_per_pixel(width)
        self.draw_grid()

        if self.columns:
            self.draw_wave(0, width, theme.MUTED, "wave")
        elif self.message:
            canvas.create_text(
                width / 2, height / 2, text=self.message, fill=theme.MUTED,
                font=self.pixel_font(theme.SIZE_HINT), tags="message",
            )

        self.draw_selection()

    def pixel_font(self, size: int) -> Tuple[str, int]:
        # Negative = pixels, like the scaled fonts of customtkinter
        return theme.font().actual("family"), -round(size * self.scaling())

    def peaks_per_pixel(self, width: int) -> List[float]:
        count = len(self.peaks)

        if count == 0:
            return []

        columns = []

        for x in range(width):
            first = x * count // width
            last = max(first + 1, (x + 1) * count // width)
            columns.append(max(self.peaks[first:last]))

        return columns

    def draw_grid(self) -> None:
        if self.bpm is None:
            return

        canvas = self.canvas
        height = canvas.winfo_height()
        top = LABEL_HEIGHT * self.scaling()
        first_x = self.x_at(bar_to_seconds(1, self.bpm))
        bar_width = self.x_at(bar_to_seconds(2, self.bpm)) - first_x

        # The numbers grow with the scaling, their distance has to as well
        step = label_step(bar_width / self.scaling())
        font = self.pixel_font(11)
        last_bar = int(seconds_to_bar(self.audio_duration, self.bpm))

        for bar in range(1, last_bar + 1):
            labeled = (bar - 1) % step == 0

            # Without a gap the lines would become a solid area
            if not labeled and bar_width < 4:
                continue

            x = first_x + (bar - 1) * bar_width

            canvas.create_line(
                x, 0 if labeled else top, x, height,
                fill=theme.BORDER, tags="grid",
            )

            if labeled:
                canvas.create_text(
                    x + theme.SPACE_XS, 2, text=str(bar), anchor="nw",
                    fill=theme.MUTED, font=font, tags="grid",
                )

    def draw_wave(self, x0: float, x1: float, color: str, tag: str,
                  stipple: str = "") -> None:
        """Outline of the waveform between two positions."""
        first = max(0, int(x0))
        last = min(len(self.columns), round(x1))

        if last - first < 2:
            return

        top = LABEL_HEIGHT * self.scaling()
        middle = (top + self.canvas.winfo_height()) / 2
        size = (self.canvas.winfo_height() - top) / 2 - theme.SPACE_XS

        upper = []
        lower = []

        for x in range(first, last):
            half = max(0.5, self.columns[x] * size)
            upper += (x, middle - half)
            lower += (middle + half, x)

        lower.reverse()

        self.canvas.create_polygon(
            upper + lower, fill=color, outline="", stipple=stipple, tags=tag,
        )

    def draw_selection(self) -> None:
        canvas = self.canvas
        canvas.delete("selection")

        if self.bars is None or self.bpm is None or canvas.winfo_width() <= 1:
            return

        height = canvas.winfo_height()
        x0, x1 = self.selection_x()

        lead_in = (self.x_at(self.bars["start_time"]), x0)
        lead_out = (x1, self.x_at(self.bars["end_time"]))

        for left, right, stipple in (
            (*lead_in, "gray50"), (x0, x1, ""), (*lead_out, "gray50"),
        ):
            if right - left > 0.5:
                canvas.create_rectangle(
                    left, 0, right, height, fill=theme.ACCENT_DARK, outline="",
                    stipple=stipple, tags=("selection", "background"),
                )
                self.draw_wave(left, right, theme.ACCENT, "selection", stipple)

        # Behind the bar lines and their numbers
        canvas.tag_lower("background")

        line_width = max(2, round(2 * self.scaling()))

        for x in (x0, x1):
            # The outermost pixels would be cut off
            x = max(1, min(x, canvas.winfo_width() - 1))
            canvas.create_line(
                x, 0, x, height, fill=theme.ACCENT, width=line_width,
                tags="selection",
            )

    # --------------------------------------------------------
    # Dragging
    # --------------------------------------------------------

    def edge_at(self, x: float) -> Optional[str]:
        """What would be dragged at x: "start", "end", "move" or None."""
        if self.bars is None or self.bpm is None:
            return None

        x0, x1 = self.selection_x()
        inside = x0 <= x <= x1
        reach = GRAB_PIXELS * self.scaling()

        if inside:
            # Short selections keep an area in the middle for moving
            reach = min(reach, (x1 - x0) / 3)

        to_start = abs(x - x0)
        to_end = abs(x - x1)

        if min(to_start, to_end) <= reach:
            return "start" if to_start < to_end else "end"

        return "move" if inside else None

    def update_cursor(self, event) -> None:
        cursors = {"start": "sb_h_double_arrow", "end": "sb_h_double_arrow",
                   "move": "fleur"}

        self.canvas.configure(cursor=cursors.get(self.edge_at(event.x), ""))

    def start_drag(self, event) -> None:
        edge = self.edge_at(event.x)

        if edge is None:
            self.drag = None
            return

        start = self.bars["chorus_bar"]
        end = self.bars["chorus_end_bar"]

        self.drag = (edge, self.bar_at(event.x) - start, start, end)

    def continue_drag(self, event) -> None:
        if self.drag is None or self.bars is None:
            return

        edge, distance, start, end = self.drag
        bar = self.bar_at(event.x)

        if edge == "move":
            bar -= distance

        new_range = drag_range(
            edge, bar, start, end,
            last_drag_bar(self.audio_duration, self.bpm),
            FINE_STEP if event.state & SHIFT_MASK else 1.0,
        )

        if new_range != (self.bars["chorus_bar"], self.bars["chorus_end_bar"]):
            self.on_change(*new_range)

    def end_drag(self, event) -> None:
        self.drag = None
        self.update_cursor(event)
