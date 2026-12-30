"""Log file for a start without a console window (pythonw.exe)."""

import datetime
import os
import sys
from typing import Optional

from .config import BASE_FOLDER


LOG_FOLDER = os.path.join(BASE_FOLDER, "logs")


def start_log(folder: str = LOG_FOLDER,
              now: Optional[datetime.datetime] = None) -> Optional[str]:
    """Without a console, write all output to the log file of the day.

    Returns its path, or None if there is a console or if the file cannot be
    written. The program works without it as well.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return None

    now = now or datetime.datetime.now()
    path = os.path.join(folder, f"log_{now:%Y-%m-%d}.txt")

    try:
        os.makedirs(folder, exist_ok=True)

        # Line by line, so that nothing is missing after a crash
        file = open(path, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return None

    sys.stdout = sys.stderr = file
    print(f"\n\n##### Started {now:%Y-%m-%d %H:%M:%S} #####\n")

    return path
