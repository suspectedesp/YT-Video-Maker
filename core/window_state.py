"""Remember the size of the main window between two starts."""

import json
from typing import Optional, Tuple


def load_size(path: str) -> Optional[Tuple[int, int]]:
    """(width, height), or None if there is no usable file."""
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)

        size = (data["width"], data["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

    # type() instead of isinstance(): True is an int as well
    if any(type(value) is not int or value <= 0 for value in size):
        return None

    return size


def save_size(path: str, width: int, height: int) -> None:
    """Errors are ignored, the window then opens in its normal size."""
    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump({"width": width, "height": height}, file)
    except OSError:
        pass
