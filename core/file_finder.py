"""Find artwork and video next to the beat, and describe files."""

import os
from typing import List, Sequence, Tuple

from .ffmpeg_tools import get_media_duration, get_video_resolution
from .time_utils import format_time


def dialog_filetypes(label: str, extensions: Sequence[str]) -> List[Tuple[str, str]]:
    """Filetypes for a file dialog, e.g. ("Audio files", "*.mp3 *.wav ...")."""
    patterns = " ".join(f"*{ext} *{ext.upper()}" for ext in extensions)

    return [(label, patterns), ("All files", "*.*")]


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)

    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"

        size /= 1024

    return f"{size:.1f} GB"


def find_candidates(folder: str, extensions: Sequence[str],
                    beat_name: str) -> List[str]:
    """Files with one of the extensions directly inside `folder`.

    Order: file names that contain the beat name first, then the newest
    files first. Subfolders (like the output folder) are not searched.
    """
    try:
        names = os.listdir(folder)
    except OSError:
        return []

    wanted = tuple(ext.lower() for ext in extensions)
    beat = beat_name.lower()
    found = []

    for name in names:
        if name.startswith((".", "~")):
            continue

        if not name.lower().endswith(wanted):
            continue

        path = os.path.join(folder, name)

        try:
            if not os.path.isfile(path) or os.path.getsize(path) == 0:
                continue

            modified = os.path.getmtime(path)
        except OSError:
            continue

        has_beat_name = beat in name.lower()

        found.append((not has_beat_name, -modified, name.lower(), path))

    found.sort()

    return [item[3] for item in found]


def describe_file(ffprobe: str, kind: str, path: str) -> Tuple[str, float]:
    """Info line for an image or video, and the time of its preview frame.

    kind is "image" or "video". Whatever cannot be read is left out.
    """
    info = [os.path.basename(path)]
    seconds = 0

    try:
        width, height = get_video_resolution(ffprobe, path)
        info.append(f"{width}x{height}")
    except Exception:
        pass

    if kind == "video":
        try:
            duration = get_media_duration(ffprobe, path)
            info.append(format_time(duration))
            seconds = duration / 2
        except Exception:
            pass

    try:
        info.append(format_size(os.path.getsize(path)))
    except OSError:
        pass

    return "   |   ".join(info), seconds
