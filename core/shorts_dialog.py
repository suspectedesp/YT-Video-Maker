"""Popup that asks which text file is the shorts.txt."""

import os
from typing import Callable, List

import customtkinter as ctk

from . import theme

# Enough to recognize the file
PREVIEW_CHARACTERS = 2000


def read_start(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read(PREVIEW_CHARACTERS)
    except OSError as error:
        return f"Could not read this file: {error}"


class ShortsDialog(ctk.CTkToplevel):
    """Offers text files, best first. They must be in the same folder.

    on_use(path) is called with the confirmed file, on_browse() if the user
    wants to look for it somewhere else. Closing the popup changes nothing.
    """

    def __init__(self, parent: ctk.CTk, paths: List[str],
                 on_use: Callable[[str], None], on_browse: Callable[[], None]):
        super().__init__(parent, fg_color=theme.BG)

        self.parent = parent
        self.paths = {os.path.basename(path): path for path in paths}
        self.on_use = on_use
        self.on_browse = on_browse

        self.title("shorts.txt")
        self.transient(parent)
        # After transient(), which resets the dark title bar. This sets it again.
        self.resizable(False, False)
        self.build()
        self.menu_changed(os.path.basename(paths[0]))
        self.center()

        # The main window waits. Only possible once the popup is visible.
        self.bind("<Map>", self.shown)
        self.bind("<Return>", lambda event: self.use())
        self.bind("<KP_Enter>", lambda event: self.use())
        self.bind("<Escape>", lambda event: self.destroy())

    def build(self) -> None:
        card = theme.card(self)
        card.pack(padx=theme.SPACE_S, pady=theme.SPACE_S)
        card.columnconfigure(0, weight=1)

        padx = theme.SPACE_L

        theme.make_label(
            card, "Is this your shorts.txt?", theme.SIZE_CARD_TITLE, bold=True
        ).grid(row=0, column=0, columnspan=3, sticky="ew", padx=padx,
               pady=(theme.SPACE_M, 0))
        theme.make_label(
            card, "No shorts.txt was found, but the beat folder has other text "
            "files. Choose the template for your description.",
            theme.SIZE_HINT, color=theme.MUTED,
        ).grid(row=1, column=0, columnspan=3, sticky="ew", padx=padx,
               pady=(0, theme.SPACE_S))

        self.menu = ctk.CTkOptionMenu(
            card, values=list(self.paths), command=self.menu_changed,
            dynamic_resizing=False, height=32,
            corner_radius=theme.FIELD_RADIUS,
            font=theme.font(), dropdown_font=theme.font(),
            fg_color=theme.FIELD, button_color=theme.FIELD,
            button_hover_color=theme.BORDER, text_color=theme.TEXT,
            dropdown_fg_color=theme.FIELD, dropdown_hover_color=theme.BORDER,
            dropdown_text_color=theme.TEXT,
        )
        self.menu.grid(row=2, column=0, columnspan=3, sticky="ew", padx=padx)

        self.preview = ctk.CTkTextbox(
            card, width=560, height=180, wrap="word", state="disabled",
            corner_radius=theme.FIELD_RADIUS, font=theme.font(theme.SIZE_HINT),
            fg_color=theme.FIELD, text_color=theme.MUTED,
            scrollbar_button_color=theme.BORDER,
            scrollbar_button_hover_color=theme.MUTED,
        )
        self.preview.grid(row=3, column=0, columnspan=3, sticky="ew", padx=padx,
                          pady=theme.SPACE_S)

        pady = (theme.SPACE_XS, theme.SPACE_L)

        theme.secondary_button(card, "Choose file…", self.browse).grid(
            row=4, column=0, sticky="w", padx=padx, pady=pady
        )
        theme.secondary_button(card, "Not now", self.destroy).grid(
            row=4, column=1, padx=(0, theme.SPACE_S), pady=pady
        )
        theme.primary_button(card, "Yes, use this file", self.use).grid(
            row=4, column=2, padx=(0, padx), pady=pady
        )

    def center(self) -> None:
        """Move the popup to the middle of the main window."""
        self.update_idletasks()

        parent = self.parent
        x = parent.winfo_rootx() + (
            parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (
            parent.winfo_height() - self.winfo_reqheight()) // 2

        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def shown(self, event) -> None:
        if event.widget is self:
            self.grab_set()
            self.focus_set()

    def menu_changed(self, name: str) -> None:
        self.menu.set(name)

        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", read_start(self.paths[name]))
        self.preview.configure(state="disabled")

    def use(self) -> None:
        path = self.paths[self.menu.get()]
        self.destroy()
        self.on_use(path)

    def browse(self) -> None:
        self.destroy()
        self.on_browse()
