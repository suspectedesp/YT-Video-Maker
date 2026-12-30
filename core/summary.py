"""Final summary in the console and in a window."""

import os
from dataclasses import dataclass
from tkinter import messagebox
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
    """Everything that was created. short_video is None if it was skipped."""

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


def format_bars(settings: Dict[str, Any]) -> str:
    return f"bar {settings['start_bar']:g} -> bar {settings['end_bar']:g}"


def format_warnings(warnings: List[str]) -> str:
    return (
        "ATTENTION - YouTube limits (YOUTUBE.txt):\n"
        + "\n".join(f"- {warning}" for warning in warnings)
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

    return notes


def build_window_text(result: RenderResult) -> str:
    """Summary for the final window, with file names and instructions."""
    parts = ["Everything has been created."]

    if result.youtube_warnings:
        parts.append(format_warnings(result.youtube_warnings))

    parts += [
        f"Folder:\n{result.output_folder}",
        f"Normal video:\n{os.path.basename(result.normal_video)}",
        f"Thumbnail:\n{os.path.basename(result.thumbnail)}",
        f"Short MP3 ({format_bars(result.settings)}):\n"
        f"{os.path.basename(result.short_mp3)}",
    ]

    if result.short_video:
        parts += [
            f"Short video:\n{os.path.basename(result.short_video)}",
            *NO_AUDIO_NOTE,
        ]

    if result.sync.files:
        parts += [
            f"Automatically aligned:\n{os.path.basename(result.sync.files[0][0])}",
            ALIGNED_NOTE,
        ]

        if result.sync.note:
            parts.append(result.sync.note)

    elif result.sync.problem:
        parts += [
            f"Auto-align was not possible:\n{result.sync.problem}",
            MANUAL_ALIGN_NOTE,
        ]

    if SHOW_TIMING:
        parts.append(f"Time per step:\n{result.timer.summary()}")

    return "\n\n".join(parts)


def show_summary(result: RenderResult) -> None:
    print("\n" + build_console_text(result))
    messagebox.showinfo("Finished", build_window_text(result))
