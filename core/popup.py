"""Base for the popups of the main window."""

import customtkinter as ctk

from . import theme


class Popup(ctk.CTkToplevel):
    """Blocks the main window while it is open. Escape closes it.

    Subclasses add their widgets and call center() afterwards.
    """

    def __init__(self, parent: ctk.CTk, title: str):
        super().__init__(parent, fg_color=theme.BG)

        self.parent = parent

        self.title(title)
        self.transient(parent)
        # After transient(), which resets the dark title bar. This sets it again.
        self.resizable(False, False)

        # The main window waits. Only possible once the popup is visible.
        self.bind("<Map>", self.shown)
        self.bind("<Escape>", lambda event: self.destroy())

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
