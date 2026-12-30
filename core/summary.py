"""Result of the rendering and its summary."""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .config import SHOW_TIMING
from .synced_short import SyncResult
from .time_utils import StepTimer

NO_AUDIO_NOTE = (
    "The Short video contains NO audio.",
    "Add the Short MP3 separately in DaVinci Resolve.",
)

ALIGNED_NOTE = (
    "This one is already cut to the selected bars and has the "
    "beat audio. Please check it once before you upload it."
)

MANUAL_ALIGN_NOTE = (
    "Align the Short video and the Short MP3 yourself in DaVinci "
    "Resolve."
)


@dataclass
class RenderResult:
    """Everything that was created. short_video is None if it was skipped.

    old_files: Shorts of an earlier run that this run did not replace
    """

    output_folder: str
    normal_video: str
    short_mp3: str
    short_video: Optional[str]
    thumbnail: str
    youtube_file: str
    youtube_warnings: List[str]
    settings: Dict[str, Any]
    sync: SyncResult
    timer: StepTimer
    old_files: List[str] = field(default_factory=list)


def format_bars(settings: Dict[str, Any]) -> str:
    return f"bar {settings['start_bar']:g} -> bar {settings['end_bar']:g}"


def format_warnings(warnings: List[str]) -> str:
    return (
        "ATTENTION - YouTube limits (YOUTUBE.txt):\n"
        + "\n".join(f"- {warning}" for warning in warnings)
    )


def format_old_files(old_files: List[str]) -> str:
    names = "\n".join(os.path.basename(path) for path in old_files)

    return (
        "These files are from an earlier run and may show other bars:\n"
        f"{names}"
    )


def build_console_text(result: RenderResult) -> str:
    """Summary for the console, with full paths."""
    parts = [
        "=" * 60 + "\nDONE\n" + "=" * 60,
        f"Folder:\n{result.output_folder}",
        f"Normal video:\n{result.normal_video}",
        f"Short MP3 ({format_bars(result.settings)}):\n{result.short_mp3}",
    ]

    if result.short_video:
        parts.append(f"Short video:\n{result.short_video}")

    for path, _, _ in result.sync.files:
        parts.append(f"Synced Short video (with audio):\n{path}")

    if result.sync.note:
        parts.append(result.sync.note)

    if result.sync.problem:
        parts.append(f"Auto-align: not possible - {result.sync.problem}")

    parts.append(f"YouTube text:\n{result.youtube_file}")

    if result.youtube_warnings:
        parts.append(format_warnings(result.youtube_warnings))

    parts.append(f"Thumbnail:\n{result.thumbnail}")

    if result.old_files:
        parts.append(format_old_files(result.old_files))

    if SHOW_TIMING:
        parts.append(f"Time per step:\n{result.timer.summary()}")

    return "\n\n".join(parts)


def result_files(result: RenderResult) -> List[Tuple[str, str]]:
    """(label, path) of every created file."""
    files = [
        ("Full video", result.normal_video),
        ("Thumbnail", result.thumbnail),
        ("Short audio", result.short_mp3),
    ]

    for number, (path, _, _) in enumerate(result.sync.files):
        label = "Aligned Short"

        if number > 0:
            label += f" (alternative {number})"

        files.append((label, path))

    if result.short_video:
        files.append(("Short without audio", result.short_video))

    files.append(("Description", result.youtube_file))

    return files


def result_notes(result: RenderResult) -> List[Tuple[str, str]]:
    """(title, text) with what is left to do for the Short video."""
    notes = []

    if result.sync.files:
        text = ALIGNED_NOTE

        if result.sync.note:
            text += f"\n\n{result.sync.note}"

        notes.append(("Aligned Short", text))

    elif result.sync.problem:
        notes.append((
            "Aligned Short",
            f"Auto-align was not possible:\n{result.sync.problem}\n\n"
            f"{MANUAL_ALIGN_NOTE}",
        ))

    if result.short_video:
        notes.append(("Short without audio", "\n".join(NO_AUDIO_NOTE)))

    if result.old_files:
        notes.append(("Old files", format_old_files(result.old_files)))

    return notes
