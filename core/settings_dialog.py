"""Ein Fenster für alle Angaben: Start-/Ende-Bar und Crop-Position mit Vorschau."""

import os
import shutil
import tempfile
import tkinter as tk
from tkinter import messagebox

from .config import (
    BEATS_PER_BAR,
    LEAD_IN_BARS,
    LEAD_OUT_BARS,
    SHORT_CROP_POSITION,
    SHORT_HEIGHT,
    SHORT_WIDTH,
)
from .ffmpeg_tools import (
    extract_frame,
    get_media_duration,
    get_video_resolution,
)
from .media_creator import get_short_crop
from .time_utils import bar_to_seconds, format_time, seconds_to_bar

PREVIEW_WIDTH = 640

# Toleranz, falls der End-Bar wegen Rundung minimal über das Beat-Ende ragt
END_TOLERANCE_SECONDS = 0.25


def fmt(value):
    """9.0 -> '9', 9.5 -> '9.5'"""
    return f"{value:g}"


class SettingsDialog:

    def __init__(self, root, ffmpeg, ffprobe, beat_name, bpm, key,
                 audio_duration, mkv_file):
        self.bpm = bpm
        self.audio_duration = audio_duration
        self.mkv_file = mkv_file
        self.max_bar = seconds_to_bar(audio_duration, bpm)

        self.result = None
        self.preview_image = None
        self.preview_error = None
        self.source_size = None
        self.canvas = None
        self.crop_scale = None

        window = tk.Toplevel(root)
        self.window = window
        window.title("Type Beat Video Maker")
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.cancel)
        window.bind("<Escape>", lambda event: self.cancel())
        window.bind("<Return>", lambda event: self.confirm())

        pad = {"padx": 12, "pady": 6}

        # --- Beat-Infos ----------------------------------------

        header = (
            f"{beat_name}   |   {bpm} BPM   |   {key}\n"
            f"Length {format_time(audio_duration)}  "
            f"(about {fmt(round(self.max_bar - 1, 1))} bars of {BEATS_PER_BAR}/4)"
        )

        tk.Label(
            window, text=header, justify="left", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", **pad)

        # --- Short MP3 (Bars) ----------------------------------

        bars_frame = tk.LabelFrame(window, text="Short MP3 (by bars)")
        bars_frame.pack(fill="x", **pad)

        default_end = 9 if self.max_bar >= 9 else max(2, int(self.max_bar))

        self.start_var = tk.StringVar(value="1")
        self.end_var = tk.StringVar(value=str(default_end))

        tk.Label(
            bars_frame,
            text="Chorus bar:" if LEAD_IN_BARS else "Start bar:",
        ).grid(
            row=0, column=0, sticky="e", padx=(12, 4), pady=6
        )
        self.start_entry = tk.Entry(bars_frame, textvariable=self.start_var, width=8)
        self.start_entry.grid(row=0, column=1, sticky="w", pady=6)

        tk.Label(
            bars_frame,
            text="Chorus end bar:" if LEAD_OUT_BARS else "End bar:",
        ).grid(
            row=0, column=2, sticky="e", padx=(20, 4), pady=6
        )
        tk.Entry(bars_frame, textvariable=self.end_var, width=8).grid(
            row=0, column=3, sticky="w", pady=6
        )

        self.info_label = tk.Label(
            bars_frame, text="", justify="left", wraplength=PREVIEW_WIDTH - 20
        )
        self.info_label.grid(
            row=1, column=0, columnspan=4, sticky="w", padx=12, pady=(0, 2)
        )

        tk.Label(
            bars_frame,
            text=(
                "The cut runs from the start of the start bar to the start "
                "of the end bar.  Example: bar 9 -> 17 = 8 bars."
                + (
                    f"\nThe Short starts {LEAD_IN_BARS:g} bar(s) before the "
                    "chorus bar (LEAD_IN_BARS in config.py)."
                    if LEAD_IN_BARS else ""
                )
                + (
                    f"\nThe Short ends {LEAD_OUT_BARS:g} bar(s) after the "
                    "end bar (LEAD_OUT_BARS in config.py)."
                    if LEAD_OUT_BARS else ""
                )
            ),
            justify="left", fg="gray40", wraplength=PREVIEW_WIDTH - 20,
        ).grid(row=2, column=0, columnspan=4, sticky="w", padx=12, pady=(0, 8))

        self.start_var.trace_add("write", lambda *args: self.update_info())
        self.end_var.trace_add("write", lambda *args: self.update_info())

        # --- Short Video Crop ----------------------------------

        if mkv_file:
            self.build_crop_section(window, ffmpeg, ffprobe, pad)

        # --- Buttons -------------------------------------------

        buttons = tk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=(6, 12))

        tk.Button(buttons, text="Start", width=12, command=self.confirm).pack(
            side="right"
        )
        tk.Button(buttons, text="Cancel", width=12, command=self.cancel).pack(
            side="right", padx=(0, 8)
        )

        self.update_info()
        self.show(window)

    # --------------------------------------------------------
    # Aufbau
    # --------------------------------------------------------

    def build_crop_section(self, window, ffmpeg, ffprobe, pad):
        crop_frame = tk.LabelFrame(window, text="Short video crop")
        crop_frame.pack(fill="x", **pad)

        self.load_preview(window, ffmpeg, ffprobe)

        if self.preview_image:
            self.canvas = tk.Canvas(
                crop_frame,
                width=self.preview_image.width(),
                height=self.preview_image.height(),
                highlightthickness=0,
            )
            self.canvas.create_image(0, 0, anchor="nw", image=self.preview_image)
            self.canvas.pack(padx=12, pady=(8, 4))
        else:
            tk.Label(
                crop_frame,
                text=f"Preview not available ({self.preview_error})",
                fg="gray40", wraplength=PREVIEW_WIDTH - 20, justify="left",
            ).pack(anchor="w", padx=12, pady=(8, 4))

        self.crop_scale = tk.Scale(
            crop_frame,
            from_=-1.0, to=1.0, resolution=0.01,
            orient="horizontal",
            length=PREVIEW_WIDTH - 20,
            label="Crop position  (-1 = left,  0 = center,  +1 = right)",
            command=lambda value: self.draw_overlay(),
        )
        self.crop_scale.set(SHORT_CROP_POSITION)
        self.crop_scale.pack(padx=12, pady=(0, 6))

        # Zu schmale Quelle: Position hat keine Wirkung
        if self.source_size:
            crop = get_short_crop(*self.source_size)

            if not crop.horizontal:
                self.crop_scale.config(state="disabled")
                tk.Label(
                    crop_frame,
                    text=(
                        "This video is narrower than 9:16, so it is cropped "
                        "at the top/bottom (centered). The position is not used."
                    ),
                    fg="gray40", wraplength=PREVIEW_WIDTH - 20, justify="left",
                ).pack(anchor="w", padx=12, pady=(0, 8))

        self.draw_overlay()

    def load_preview(self, window, ffmpeg, ffprobe):
        """Holt ein Bild aus der Mitte des Videos für die Vorschau."""
        temp_dir = tempfile.mkdtemp(prefix="beatmaker_")

        try:
            self.source_size = get_video_resolution(ffprobe, self.mkv_file)

            duration = get_media_duration(ffprobe, self.mkv_file)
            frame_file = os.path.join(temp_dir, "frame.png")

            extract_frame(
                ffmpeg, self.mkv_file, duration / 2, frame_file, PREVIEW_WIDTH
            )

            # PhotoImage liest die Datei sofort, danach kann sie gelöscht werden
            self.preview_image = tk.PhotoImage(master=window, file=frame_file)

        except Exception as error:
            self.preview_error = str(error)

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def show(self, window):
        window.update_idletasks()

        x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
        y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 3)
        window.geometry(f"+{x}+{y}")

        window.lift()
        window.focus_force()

        self.start_entry.focus_set()
        self.start_entry.select_range(0, "end")

    # --------------------------------------------------------
    # Vorschau
    # --------------------------------------------------------

    def draw_overlay(self):
        """Zeichnet den 9:16 Ausschnitt über das Vorschaubild."""
        if self.canvas is None or self.source_size is None:
            return

        crop = get_short_crop(*self.source_size, self.crop_scale.get())

        width = self.preview_image.width()
        height = self.preview_image.height()
        factor = width / crop.scaled_width

        x0 = crop.x * factor
        y0 = crop.y * factor
        x1 = min(x0 + SHORT_WIDTH * factor, width)
        y1 = min(y0 + SHORT_HEIGHT * factor, height)

        self.canvas.delete("overlay")

        # Bereiche außerhalb des Ausschnitts abdunkeln
        outside = (
            (0, 0, x0, height),
            (x1, 0, width, height),
            (x0, 0, x1, y0),
            (x0, y1, x1, height),
        )

        for left, top, right, bottom in outside:
            if right - left > 0.5 and bottom - top > 0.5:
                self.canvas.create_rectangle(
                    left, top, right, bottom,
                    fill="black", stipple="gray50", outline="",
                    tags="overlay",
                )

        self.canvas.create_rectangle(
            x0, y0, x1 - 1, y1 - 1,
            outline="red", width=2, tags="overlay",
        )

    # --------------------------------------------------------
    # Eingaben prüfen
    # --------------------------------------------------------

    def read_bars(self):
        """Liest Start-/End-Bar, wendet Vor-/Nachlauf an und rechnet in Sekunden um.

        Gibt ein Dict zurück:
          chorus_bar:     der eingegebene Start-Bar
          start_bar:      Bar, an dem der Schnitt tatsächlich beginnt
                          (chorus_bar minus LEAD_IN_BARS, mindestens 1)
          chorus_end_bar: der eingegebene End-Bar
          end_bar:        Bar, an dem der Schnitt tatsächlich endet
                          (chorus_end_bar plus LEAD_OUT_BARS, höchstens Beat-Ende)
        """
        try:
            chorus_bar = float(self.start_var.get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("Start bar must be a number, for example 9.")

        try:
            chorus_end_bar = float(self.end_var.get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("End bar must be a number, for example 17.")

        if chorus_bar < 1:
            raise ValueError("Bars start at 1.")

        if chorus_end_bar <= chorus_bar:
            raise ValueError("The end bar must be after the start bar.")

        # Die Eingaben selbst müssen im Beat liegen ...
        entered_start_time = bar_to_seconds(chorus_bar, self.bpm)
        entered_end_time = bar_to_seconds(chorus_end_bar, self.bpm)

        if entered_start_time >= self.audio_duration:
            raise ValueError(
                "The start bar is after the end of the beat "
                f"(the beat ends at bar {fmt(round(self.max_bar, 1))})."
            )

        if entered_end_time > self.audio_duration + END_TOLERANCE_SECONDS:
            raise ValueError(
                "The end bar is after the end of the beat "
                f"(the beat ends at bar {fmt(round(self.max_bar, 1))})."
            )

        # ... Vor- und Nachlauf werden bei Bedarf begrenzt.
        start_bar = max(1.0, chorus_bar - LEAD_IN_BARS)
        start_time = max(0.0, bar_to_seconds(start_bar, self.bpm))

        end_bar = chorus_end_bar + LEAD_OUT_BARS
        end_time = bar_to_seconds(end_bar, self.bpm)

        if end_time > self.audio_duration:
            if end_time > self.audio_duration + END_TOLERANCE_SECONDS:
                end_bar = self.max_bar

            end_time = self.audio_duration

        return {
            "chorus_bar": chorus_bar,
            "start_bar": start_bar,
            "chorus_end_bar": chorus_end_bar,
            "end_bar": end_bar,
            "start_time": start_time,
            "end_time": end_time,
        }

    def update_info(self):
        try:
            bars = self.read_bars()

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

            if LEAD_IN_BARS:
                text += (
                    f"\nChorus starts at bar {fmt(bars['chorus_bar'])}, "
                    f"Short starts {fmt(lead_in)} bar(s) earlier"
                )

                if lead_in < LEAD_IN_BARS:
                    text += " (limited by the start of the beat)"

            if LEAD_OUT_BARS:
                text += (
                    f"\nChorus ends at bar {fmt(bars['chorus_end_bar'])}, "
                    f"Short ends {fmt(round(lead_out, 2))} bar(s) later"
                )

                if lead_out < LEAD_OUT_BARS - 0.01:
                    text += " (limited by the end of the beat)"

            color = "black"

        except ValueError as error:
            text = str(error)
            color = "#b00020"

        self.info_label.config(text=text, fg=color)

    # --------------------------------------------------------
    # Buttons
    # --------------------------------------------------------

    def confirm(self):
        try:
            bars = self.read_bars()
        except ValueError as error:
            messagebox.showerror("Invalid input", str(error), parent=self.window)
            return

        if self.crop_scale is not None:
            crop_position = float(self.crop_scale.get())
        else:
            crop_position = SHORT_CROP_POSITION

        self.result = {
            "chorus_bar": bars["chorus_bar"],
            "start_bar": bars["start_bar"],
            "chorus_end_bar": bars["chorus_end_bar"],
            "end_bar": bars["end_bar"],
            "start_time": bars["start_time"],
            "end_time": bars["end_time"],
            "crop_position": crop_position,
        }

        self.window.destroy()

    def cancel(self):
        self.result = None
        self.window.destroy()


def ask_settings(root, ffmpeg, ffprobe, beat_name, bpm, key,
                 audio_duration, mkv_file):
    """Zeigt das Fenster. Gibt ein Dict mit den Angaben zurück, bei Abbruch None."""
    dialog = SettingsDialog(
        root, ffmpeg, ffprobe, beat_name, bpm, key, audio_duration, mkv_file
    )

    root.wait_window(dialog.window)

    return dialog.result