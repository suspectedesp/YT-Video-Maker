"""Helpers shared by the windows."""

import tkinter as tk


def center_window(window: tk.Toplevel) -> None:
    """Center the window horizontally, a bit above the middle of the screen."""
    window.update_idletasks()

    x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
    y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 3)
    window.geometry(f"+{x}+{y}")
