"""Helpers shared by the windows."""

import os
import subprocess
import sys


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
