"""Helpers shared by the windows."""

import os
import subprocess
import sys
import tkinter as tk


def open_path(path: str) -> None:
    """Open a folder in the file explorer, or a file in its default program."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])
    except Exception as error:
        print(f"Could not open {path}: {error}")


def center_window(window: tk.Toplevel) -> None:
    """Center the window horizontally, a bit above the middle of the screen."""
    window.update_idletasks()

    x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
    y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 3)
    window.geometry(f"+{x}+{y}")
