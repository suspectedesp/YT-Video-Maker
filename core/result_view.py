"""Page with the created files."""

import os
from typing import Callable

import customtkinter as ctk

from . import theme
from .config import SHOW_TIMING
from .summary import RenderResult, format_warnings, result_files, result_notes
from .theme import make_label, small_button, wrap_labels
from .ui_utils import open_path


class ResultView(ctk.CTkFrame):

    def __init__(self, parent, result: RenderResult, on_new: Callable[[], None]):
        super().__init__(parent, fg_color="transparent")

        self.result = result
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.content = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.BORDER,
            scrollbar_button_hover_color=theme.MUTED,
        )
        self.content.grid(row=0, column=0, sticky="nsew")
        self.content.columnconfigure(0, weight=1)

        if result.youtube_warnings:
            self.add_text_card(
                "Check the description",
                format_warnings(result.youtube_warnings), theme.WARNING,
            )

        self.add_file_card()

        for title, text in result_notes(result):
            self.add_text_card(title, text, theme.WARNING)

        if SHOW_TIMING:
            self.add_text_card("Time per step", result.timer.summary())

        self.build_footer(on_new)

    def add_card(self) -> ctk.CTkFrame:
        card = theme.card(self.content)
        card.pack(fill="x", padx=theme.SPACE_S, pady=(theme.SPACE_S, theme.SPACE_XS))

        return card

    def add_file_card(self) -> None:
        card = self.add_card()
        card.columnconfigure(1, weight=1)

        make_label(
            card, "Everything has been created", theme.SIZE_TITLE, bold=True,
            color=theme.SUCCESS,
        ).grid(row=0, column=0, columnspan=3, sticky="ew", padx=theme.SPACE_L,
               pady=(theme.SPACE_M, theme.SPACE_S))

        for row, (label, path) in enumerate(result_files(self.result), start=1):
            make_label(card, label).grid(
                row=row, column=0, sticky="ew",
                padx=(theme.SPACE_L, theme.SPACE_XL), pady=theme.SPACE_XS,
            )
            make_label(card, os.path.basename(path), color=theme.MUTED).grid(
                row=row, column=1, sticky="ew", pady=theme.SPACE_XS
            )
            small_button(
                card, "Open", lambda path=path: open_path(path), width=64
            ).grid(row=row, column=2, padx=theme.SPACE_L, pady=theme.SPACE_XS)

        folder = make_label(
            card, self.result.output_folder, theme.SIZE_HINT, color=theme.MUTED
        )
        folder.grid(row=99, column=0, columnspan=3, sticky="ew",
                    padx=theme.SPACE_L, pady=(theme.SPACE_S, theme.SPACE_M))

        wrap_labels(card, (folder,))

    def add_text_card(self, title: str, text: str,
                      color: str = theme.TEXT) -> None:
        card = self.add_card()

        make_label(
            card, title, theme.SIZE_CARD_TITLE, bold=True, color=color
        ).pack(fill="x", padx=theme.SPACE_L,
               pady=(theme.SPACE_M, theme.SPACE_XS))

        label = make_label(card, text)
        label.pack(fill="x", padx=theme.SPACE_L, pady=(0, theme.SPACE_M))

        wrap_labels(card, (label,))

    def build_footer(self, on_new: Callable[[], None]) -> None:
        footer = ctk.CTkFrame(self, fg_color=theme.SURFACE, corner_radius=0)
        footer.grid(row=1, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)

        self.status = make_label(footer, color=theme.MUTED)
        self.status.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_L)

        buttons = (
            theme.secondary_button(
                footer, "Copy description", self.copy_description
            ),
            theme.secondary_button(
                footer, "Open folder",
                lambda: open_path(self.result.output_folder),
            ),
            theme.primary_button(footer, "New video", on_new),
        )

        for column, button in enumerate(buttons, start=1):
            button.grid(row=0, column=column, pady=theme.SPACE_M,
                        padx=(0, theme.SPACE_L if column == 3 else theme.SPACE_S))

        wrap_labels(footer, (self.status,), reserved=500)

    def copy_description(self) -> None:
        try:
            with open(self.result.youtube_file, "r", encoding="utf-8") as file:
                text = file.read()
        except (OSError, ValueError) as error:
            self.status.configure(
                text=f"Could not read the description: {error}",
                text_color=theme.ERROR,
            )
            return

        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.configure(
            text="Description copied.", text_color=theme.SUCCESS
        )
