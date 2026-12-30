"""Page with the steps and the progress of the rendering."""

from typing import Callable, Dict, List, Optional

import customtkinter as ctk

from . import theme
from .render_job import STEP_LABELS
from .theme import make_label, show_or_hide, wrap_labels

# state: (symbol, color, text)
STATES = {
    "waiting": ("○", theme.MUTED, ""),
    "running": ("●", theme.ACCENT, "Running"),
    "done": ("✓", theme.SUCCESS, "Done"),
    "skipped": ("–", theme.MUTED, "Skipped"),
    "failed": ("✕", theme.ERROR, "Failed"),
}


class ProgressView(ctk.CTkFrame):

    def __init__(self, parent, steps: List[str], on_cancel: Callable[[], None]):
        super().__init__(parent, fg_color="transparent")

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.states: Dict[str, str] = {}
        self.rows = {}

        content = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.BORDER,
            scrollbar_button_hover_color=theme.MUTED,
        )
        content.grid(row=0, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)

        card = theme.card(content)
        card.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_S,
                  pady=theme.SPACE_S)
        card.columnconfigure(1, weight=1)

        self.title = make_label(
            card, "Creating your files…", theme.SIZE_TITLE, bold=True
        )
        self.title.grid(row=0, column=0, columnspan=3, sticky="ew",
                        padx=theme.SPACE_L, pady=theme.SPACE_M)

        for number, step in enumerate(steps):
            self.build_step(card, step, 1 + 2 * number)

        wrap_labels(
            card, [detail for _, _, detail in self.rows.values()], reserved=80
        )

        self.build_footer(on_cancel)

    def build_step(self, card, step: str, row: int) -> None:
        symbol = make_label(card)
        symbol.grid(row=row, column=0, padx=(theme.SPACE_L, theme.SPACE_S),
                    pady=theme.SPACE_XS)

        make_label(card, STEP_LABELS[step]).grid(
            row=row, column=1, sticky="ew", pady=theme.SPACE_XS
        )

        state_label = make_label(card, size=theme.SIZE_HINT)
        state_label.grid(row=row, column=2, padx=theme.SPACE_L,
                         pady=theme.SPACE_XS)

        detail = make_label(card, size=theme.SIZE_HINT, color=theme.MUTED)
        detail.grid(row=row + 1, column=1, columnspan=2, sticky="ew",
                    padx=(0, theme.SPACE_L), pady=(0, theme.SPACE_S))

        self.rows[step] = (symbol, state_label, detail)
        self.set_step(step, "waiting")

    def build_footer(self, on_cancel: Callable[[], None]) -> None:
        footer = ctk.CTkFrame(self, fg_color=theme.SURFACE, corner_radius=0)
        footer.grid(row=1, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.footer = footer

        self.bar = ctk.CTkProgressBar(
            footer, fg_color=theme.FIELD, progress_color=theme.ACCENT,
        )
        self.bar.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_L)

        self.percent = make_label(footer, color=theme.MUTED)
        self.percent.configure(width=40, anchor="e")
        self.percent.grid(row=0, column=1)

        self.buttons = ctk.CTkFrame(footer, fg_color="transparent")
        self.buttons.grid(row=0, column=2, padx=theme.SPACE_L,
                          pady=theme.SPACE_M)

        self.cancel_button = theme.secondary_button(
            self.buttons, "Cancel", on_cancel
        )
        self.cancel_button.pack(side="left")

        self.determinate = True
        self.show_waiting_bar()

    # --------------------------------------------------------
    # Progress
    # --------------------------------------------------------

    def show_waiting_bar(self) -> None:
        """Moving bar without a percentage."""
        if self.determinate:
            self.determinate = False
            self.bar.configure(mode="indeterminate")
            self.bar.start()

        self.percent.configure(text="")

    def set_step(self, step: str, state: str, detail: str = "") -> None:
        """state is one of STATES."""
        self.states[step] = state

        symbol, color, text = STATES[state]
        symbol_label, state_label, detail_label = self.rows[step]

        symbol_label.configure(text=symbol, text_color=color)
        state_label.configure(text=text, text_color=color)
        show_or_hide(detail_label, detail)

        if state == "running":
            self.show_waiting_bar()

    def set_progress(self, fraction: float) -> None:
        """Progress of the encode that is running, 0.0 to 1.0."""
        if not self.determinate:
            self.determinate = True
            self.bar.stop()
            self.bar.configure(mode="determinate")

        self.bar.set(fraction)
        self.percent.configure(text=f"{fraction * 100:.0f} %")

    def show_cancelling(self) -> None:
        self.cancel_button.configure(text="Cancelling…", state="disabled")

    # --------------------------------------------------------
    # Error
    # --------------------------------------------------------

    def show_failed(self, title: str, message: str, on_back: Callable[[], None],
                    on_open_folder: Optional[Callable[[], None]]) -> None:
        """Mark the running step as failed and replace the cancel button."""
        self.bar.stop()
        self.bar.grid_remove()
        self.percent.grid_remove()
        self.title.configure(text=title, text_color=theme.ERROR)

        running = [
            step for step, state in self.states.items() if state == "running"
        ]

        if running:
            self.set_failed_step(running[-1], message)
        else:
            # Before the first step, for example without an output folder
            error = make_label(self.footer, message, color=theme.ERROR)
            error.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_L)
            wrap_labels(self.footer, (error,), reserved=360)

        self.cancel_button.destroy()

        if on_open_folder is not None:
            theme.secondary_button(
                self.buttons, "Open folder", on_open_folder
            ).pack(side="left", padx=(0, theme.SPACE_S))

        theme.primary_button(self.buttons, "Back", on_back).pack(side="left")

    def set_failed_step(self, step: str, message: str) -> None:
        self.set_step(step, "failed", message)
        self.bar.stop()
        self.rows[step][2].configure(text_color=theme.ERROR)
