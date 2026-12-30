"""Create the aligned Short video, with alternatives if the beat repeats."""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .audio_sync import choose_cuts, find_alignment
from .ffmpeg_tools import RenderCancelled, RunControl, get_media_duration
from .media_creator import create_synced_short
from .time_utils import StepTimer, seconds_to_bar


@dataclass
class SyncResult:
    """Result of the automatic alignment.

    files:   (path, offset, video_start) per variant, most likely first
    note:    text if the beat repeats and there are several variants
    problem: reason if nothing was created
    """

    files: List[Tuple[str, float, float]] = field(default_factory=list)
    note: Optional[str] = None
    problem: Optional[str] = None


def describe_offset(offset: float, bpm: float) -> str:
    """Short description of where in the beat the recording starts."""
    if offset >= 0:
        return f"the recording starts at bar {seconds_to_bar(offset, bpm):.1f} of the beat"

    return f"the beat starts {-offset:.1f}s into the recording"


def alt_path(output_file: str, number: int) -> str:
    base, extension = os.path.splitext(output_file)

    return f"{base}_ALT{number}{extension}"


def describe_variants(files: List[Tuple[str, float, float]], bpm: float) -> str:
    """Explain why there are several variants and which one is which."""
    lines = [
        "Your beat repeats (loop), so the audio fits at several "
        "places and the sound alone cannot tell which part of the "
        "recording belongs to your bars."
    ]

    for index, (path, offset, _) in enumerate(files):
        label = "Best guess" if index == 0 else f"Alternative {index}"

        lines.append(
            f"{label} ({os.path.basename(path)}): "
            f"{describe_offset(offset, bpm)}."
        )

    if len(files) > 1:
        lines.append(
            "Check the picture. If it is the wrong part of the "
            "recording, use one of the alternatives."
        )
    else:
        lines.append("Only this position fits the selected bars.")

    return "\n".join(lines)


def try_synced_short(ffmpeg: str, ffprobe: str, mkv_file: str, audio_file: str,
                     output_file: str, settings: Dict[str, Any], bpm: float,
                     timer: StepTimer,
                     control: Optional[RunControl] = None) -> SyncResult:
    """Try to align the short video with the beat automatically.

    Failure is not an error: it just falls back to the manual workflow
    (video without audio, aligned by hand in DaVinci). Only a cancellation
    leaves this function as an exception (RenderCancelled).
    """
    print("\nChecking if the MKV audio can be aligned with the beat...")

    start_time = settings["start_time"]
    end_time = settings["end_time"]

    try:
        with timer.step("Auto-align: audio analysis"):
            offsets, message = find_alignment(
                ffmpeg, ffprobe, mkv_file, audio_file
            )

        # The analysis itself cannot be interrupted
        if control is not None:
            control.check()

        if not offsets:
            return SyncResult(problem=message)

        print(message)

        mkv_duration = get_media_duration(ffprobe, mkv_file)

        cuts, problem = choose_cuts(offsets, start_time, end_time, mkv_duration)

        if not cuts:
            return SyncResult(problem=problem)

        files = []

        for index, (offset, video_start) in enumerate(cuts):
            path = output_file if index == 0 else alt_path(output_file, index)

            print(f"\nVariant {index + 1}: {describe_offset(offset, bpm)}")

            label = (
                "Aligned Short video"
                if len(cuts) == 1
                else f"Aligned Short video (variant {index + 1})"
            )

            with timer.step(label):
                create_synced_short(
                    ffmpeg, ffprobe, mkv_file, audio_file, path,
                    video_start, start_time, end_time - start_time,
                    settings["crop_position"], control,
                )

            files.append((path, offset, video_start))

        note = describe_variants(files, bpm) if len(offsets) > 1 else None

        return SyncResult(files, note)

    except RenderCancelled:
        raise

    except Exception as error:
        return SyncResult(problem=f"Automatic alignment failed: {error}")
