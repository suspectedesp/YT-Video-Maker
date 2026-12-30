"""The user's own settings. They replace the defaults from config.py.

The other modules read these settings as config.NAME, so changes work
without a restart.
"""

import json
import math
from typing import Any, Callable, Dict

from . import config


def is_text(value: Any) -> bool:
    return isinstance(value, str)


def is_bar_count(value: Any) -> bool:
    # True is an int as well
    return (
        type(value) in (int, float) and math.isfinite(value) and value >= 0
    )


# Everything that can be changed in the window, and which values are valid
CHECKS: Dict[str, Callable[[Any], bool]] = {
    "BEFORE_TIMESTAMPS": is_text,
    "AFTER_TIMESTAMPS": is_text,
    "LEAD_IN_BARS": is_bar_count,
    "LEAD_OUT_BARS": is_bar_count,
    "SYNC_ASSUME_RECORDING_STARTS": lambda value: value in ("bars", "beat"),
    "ALWAYS_CREATE_FULL_SHORT": lambda value: isinstance(value, bool),
    "THUMBNAIL_MODE": lambda value: value in ("fit", "fill"),
}

# Read before apply() changes them
DEFAULTS: Dict[str, Any] = {name: getattr(config, name) for name in CHECKS}


def current() -> Dict[str, Any]:
    return {name: getattr(config, name) for name in CHECKS}


def apply(values: Dict[str, Any]) -> None:
    """Use these values from now on, and the default for all others."""
    for name, default in DEFAULTS.items():
        setattr(config, name, values.get(name, default))


def load(path: str) -> Dict[str, Any]:
    """The valid values from the file, {} if there is no usable file."""
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f"Could not read {path}: {error}")
        return {}

    if not isinstance(data, dict):
        print(f"Could not read {path}: unexpected content")
        return {}

    values = {}

    for name, value in data.items():
        if name in CHECKS and CHECKS[name](value):
            values[name] = value
        else:
            print(f"Ignored in {path}: {name}")

    return values


def save(path: str, values: Dict[str, Any]) -> None:
    """Only saves what differs from the defaults. Raises OSError."""
    changes = {
        name: value for name, value in values.items()
        if value != DEFAULTS[name]
    }

    with open(path, "w", encoding="utf-8") as file:
        json.dump(changes, file, indent=2, ensure_ascii=False)
