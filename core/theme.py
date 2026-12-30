"""Colors, fonts and basic widgets of the main window."""

import sys
import tkinter as tk
from typing import Any, Callable, Optional, Sequence

import customtkinter as ctk

BG = "#121317"
SURFACE = "#1B1D23"         # cards
FIELD = "#252830"           # entry fields, canvases, secondary buttons
BORDER = "#30343E"
TEXT = "#F2F3F5"
MUTED = "#9AA0AC"
ACCENT = "#FF8A4C"          # main button, selection, crop frame, progress
ACCENT_HOVER = "#FF9C66"
ACCENT_DARK = "#3D2A20"     # behind the selected part of the waveform
ON_ACCENT = "#1A120C"       # text on ACCENT

# Status colors, always together with a text:
# something is wrong / the user has to do or check something / all good
ERROR = "#FF7373"
WARNING = "#F2B84B"
SUCCESS = "#4CC38A"

SIZE_TITLE = 20
SIZE_CARD_TITLE = 14
SIZE_TEXT = 13
SIZE_HINT = 12

# The only distances between widgets
SPACE_XS = 4
SPACE_S = 8
SPACE_M = 12
SPACE_L = 16
SPACE_XL = 24

CARD_RADIUS = 10
FIELD_RADIUS = 6
BUTTON_HEIGHT = 36

# Other systems use the default font of customtkinter
FONT_FAMILIES = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}


def setup() -> None:
    """Call this once, before the window is created."""
    ctk.set_appearance_mode("dark")


def font(size: int = SIZE_TEXT, bold: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(
        family=FONT_FAMILIES.get(sys.platform),
        size=size,
        weight="bold" if bold else "normal",
    )


def card(parent: Any) -> ctk.CTkFrame:
    return ctk.CTkFrame(
        parent, fg_color=SURFACE, corner_radius=CARD_RADIUS, border_width=0,
    )


def primary_button(parent: Any, text: str,
                   command: Callable[[], Any]) -> ctk.CTkButton:
    """The most important action. Only one per page."""
    return ctk.CTkButton(
        parent, text=text, command=command,
        height=BUTTON_HEIGHT, corner_radius=FIELD_RADIUS,
        fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ON_ACCENT,
        font=font(bold=True),
    )


def secondary_button(parent: Any, text: str,
                     command: Callable[[], Any]) -> ctk.CTkButton:
    return ctk.CTkButton(
        parent, text=text, command=command,
        height=BUTTON_HEIGHT, corner_radius=FIELD_RADIUS,
        fg_color=FIELD, hover_color=BORDER, text_color=TEXT,
        font=font(),
    )


def make_label(parent, text: str = "", size: int = SIZE_TEXT,
               bold: bool = False, color: str = TEXT) -> ctk.CTkLabel:
    return ctk.CTkLabel(
        parent, text=text, font=font(size, bold), text_color=color,
        anchor="w", justify="left",
    )


def make_entry(parent, variable: tk.StringVar) -> ctk.CTkEntry:
    return ctk.CTkEntry(
        parent, textvariable=variable, width=72, font=font(),
        corner_radius=FIELD_RADIUS, border_width=1,
        fg_color=FIELD, border_color=BORDER, text_color=TEXT,
    )


def small_button(parent, text: str, command: Callable[[], Any],
                 width: int = 44) -> ctk.CTkButton:
    button = secondary_button(parent, text, command)
    button.configure(width=width, height=28)

    return button


def wrap_labels(container: ctk.CTkFrame, labels: Sequence[ctk.CTkLabel],
                reserved: int = 2 * SPACE_L) -> None:
    """Break the lines of the labels at the width of the container."""

    def update(event):
        scaling = ctk.ScalingTracker.get_widget_scaling(container)
        width = max(1, int(event.width / scaling) - reserved)

        for label in labels:
            label.configure(wraplength=width)

    container.bind("<Configure>", update)


def show_or_hide(label: ctk.CTkLabel, text: Optional[str]) -> None:
    """Empty labels take no space. The label must be in a grid."""
    label.configure(text=text or "")

    if text:
        label.grid()
    else:
        label.grid_remove()
