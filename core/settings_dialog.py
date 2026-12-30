"""Popup for the description text and the most common settings."""

import tkinter as tk
from typing import Any, Callable, Dict

import customtkinter as ctk

from . import theme
from .bar_range import fmt, read_number
from .popup import Popup

# Text in the window -> value in config.py
RECORDING_STARTS = {
    "The selected bars": "bars",
    "The start of the beat": "beat",
}
THUMBNAIL_MODES = {
    "Whole artwork": "fit",
    "Fill the frame": "fill",
}


def label_of(choices: Dict[str, str], value: str) -> str:
    return next(label for label, choice in choices.items() if choice == value)


def read_bar_count(name: str, text: str) -> float:
    message = f"{name} must be a number, 0 or more."
    value = read_number(text, message)

    if value < 0:
        raise ValueError(message)

    return value


class SettingsDialog(Popup):
    """values and defaults: see user_settings.

    on_save(values) is called with the new values. If it raises OSError, the
    popup shows the error and stays open. Closing the popup changes nothing.
    """

    def __init__(self, parent: ctk.CTk, values: Dict[str, Any],
                 defaults: Dict[str, Any],
                 on_save: Callable[[Dict[str, Any]], None]):
        super().__init__(parent, "Settings for all beats")

        self.defaults = defaults
        self.on_save = on_save

        self.build()
        self.show(values)
        self.center()

    def build(self) -> None:
        card = theme.card(self)
        card.pack(padx=theme.SPACE_S, pady=theme.SPACE_S)
        card.columnconfigure(1, weight=1)

        self.card = card
        self.lead_in = tk.StringVar(card)
        self.lead_out = tk.StringVar(card)

        self.before = self.add_textbox(0, "Description before the timestamps")
        self.after_text = self.add_textbox(
            2, "Description after the timestamps"
        )

        theme.make_label(
            card, "BEATNAME is replaced with the name of the beat.",
            theme.SIZE_HINT, color=theme.MUTED,
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=theme.SPACE_L,
               pady=(0, theme.SPACE_S))

        bars = ctk.CTkFrame(card, fg_color="transparent")
        theme.make_entry(bars, self.lead_in).pack(side="left")
        theme.make_label(bars, "Lead-out bars").pack(
            side="left", padx=(theme.SPACE_XL, theme.SPACE_S)
        )
        theme.make_entry(bars, self.lead_out).pack(side="left")
        self.add_row(5, "Lead-in bars", bars)

        self.recording = self.add_choice(
            6, "If a beat repeats, the recording starts at", RECORDING_STARTS
        )
        self.thumbnail = self.add_choice(7, "Thumbnail", THUMBNAIL_MODES)

        self.full_short = ctk.CTkCheckBox(
            card, text="Always create the Short without audio as well",
            font=theme.font(), text_color=theme.TEXT,
            fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
            checkmark_color=theme.ON_ACCENT, border_color=theme.MUTED,
            border_width=2, checkbox_width=20, checkbox_height=20,
        )
        self.full_short.grid(row=8, column=0, columnspan=2, sticky="w",
                             padx=theme.SPACE_L, pady=theme.SPACE_S)

        self.error = theme.make_label(card, color=theme.ERROR)
        self.error.configure(wraplength=520)
        self.error.grid(row=9, column=0, columnspan=2, sticky="w",
                        padx=theme.SPACE_L)
        self.error.grid_remove()

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=10, column=0, columnspan=2, sticky="ew",
                     padx=theme.SPACE_L, pady=(theme.SPACE_S, theme.SPACE_L))
        buttons.columnconfigure(0, weight=1)

        theme.secondary_button(buttons, "Reset to defaults", self.reset).grid(
            row=0, column=0, sticky="w"
        )
        theme.secondary_button(buttons, "Cancel", self.destroy).grid(
            row=0, column=1, padx=theme.SPACE_S
        )
        theme.primary_button(buttons, "Save", self.save).grid(row=0, column=2)

    def add_textbox(self, row: int, title: str) -> ctk.CTkTextbox:
        theme.make_label(self.card, title).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=theme.SPACE_L,
            pady=(theme.SPACE_S, theme.SPACE_XS),
        )

        textbox = ctk.CTkTextbox(
            self.card, width=560, height=64, wrap="word", undo=True,
            corner_radius=theme.FIELD_RADIUS, font=theme.font(),
            fg_color=theme.FIELD, text_color=theme.TEXT,
            scrollbar_button_color=theme.BORDER,
            scrollbar_button_hover_color=theme.MUTED,
        )
        textbox.grid(row=row + 1, column=0, columnspan=2, sticky="ew",
                     padx=theme.SPACE_L)

        return textbox

    def add_row(self, row: int, title: str, widget: Any) -> None:
        theme.make_label(self.card, title).grid(
            row=row, column=0, sticky="w", padx=theme.SPACE_L,
            pady=theme.SPACE_XS,
        )
        widget.grid(row=row, column=1, sticky="w", padx=(0, theme.SPACE_L),
                    pady=theme.SPACE_XS)

    def add_choice(self, row: int, title: str,
                   choices: Dict[str, str]) -> ctk.CTkSegmentedButton:
        button = ctk.CTkSegmentedButton(
            self.card, values=list(choices), height=28,
            corner_radius=theme.FIELD_RADIUS, font=theme.font(),
            text_color=theme.TEXT, fg_color=theme.FIELD,
            unselected_color=theme.FIELD, unselected_hover_color=theme.BORDER,
            selected_color=theme.BORDER, selected_hover_color=theme.BORDER,
        )
        self.add_row(row, title, button)

        return button

    def show(self, values: Dict[str, Any]) -> None:
        """Fill in all fields."""
        for textbox, name in ((self.before, "BEFORE_TIMESTAMPS"),
                              (self.after_text, "AFTER_TIMESTAMPS")):
            textbox.delete("1.0", "end")
            textbox.insert("1.0", values[name].strip("\r\n"))

        self.lead_in.set(fmt(values["LEAD_IN_BARS"]))
        self.lead_out.set(fmt(values["LEAD_OUT_BARS"]))
        self.recording.set(
            label_of(RECORDING_STARTS, values["SYNC_ASSUME_RECORDING_STARTS"])
        )
        self.thumbnail.set(label_of(THUMBNAIL_MODES, values["THUMBNAIL_MODE"]))

        if values["ALWAYS_CREATE_FULL_SHORT"]:
            self.full_short.select()
        else:
            self.full_short.deselect()

        theme.show_or_hide(self.error, None)

    def read(self) -> Dict[str, Any]:
        """All fields. Raises ValueError if a number is invalid."""
        return {
            "BEFORE_TIMESTAMPS": self.before.get("1.0", "end").strip("\r\n"),
            "AFTER_TIMESTAMPS": self.after_text.get("1.0", "end").strip("\r\n"),
            "LEAD_IN_BARS": read_bar_count("Lead-in", self.lead_in.get()),
            "LEAD_OUT_BARS": read_bar_count("Lead-out", self.lead_out.get()),
            "SYNC_ASSUME_RECORDING_STARTS": RECORDING_STARTS[self.recording.get()],
            "ALWAYS_CREATE_FULL_SHORT": bool(self.full_short.get()),
            "THUMBNAIL_MODE": THUMBNAIL_MODES[self.thumbnail.get()],
        }

    def reset(self) -> None:
        """Only fills in the defaults, "Save" makes them permanent."""
        self.show(self.defaults)

    def save(self) -> None:
        try:
            self.on_save(self.read())
        except ValueError as error:
            theme.show_or_hide(self.error, str(error))
        except OSError as error:
            theme.show_or_hide(self.error, f"Could not save the settings: {error}")
        else:
            self.destroy()
