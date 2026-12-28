"""FFmpeg / FFprobe: locate the programs, run them and read media data."""

import json
import os
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .config import BASE_FOLDER, CORE_FOLDER

if TYPE_CHECKING:
    import numpy


def find_ffmpeg() -> Tuple[Optional[str], Optional[str]]:
    """Look for ffmpeg/ffprobe in the project folder, core/ and PATH.

    Returns (ffmpeg, ffprobe), or (None, None) if nothing was found.
    """
    suffix = ".exe" if sys.platform.startswith("win") else ""

    for folder in (BASE_FOLDER, CORE_FOLDER):
        ffmpeg = os.path.join(folder, "ffmpeg" + suffix)
        ffprobe = os.path.join(folder, "ffprobe" + suffix)

        if os.path.isfile(ffmpeg) and os.path.isfile(ffprobe):
            return ffmpeg, ffprobe

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")

    if ffmpeg and ffprobe:
        return ffmpeg, ffprobe

    return None, None


def run_command(command: List[str]) -> None:
    """Run an FFmpeg command and raise an error if it fails."""
    print("\nRunning FFmpeg...")

    result = subprocess.run(command)

    if result.returncode != 0:
        raise RuntimeError("FFmpeg returned an error.")


def get_media_duration(ffprobe: str, media_file: str) -> float:
    """Length of an audio/video file in seconds."""
    command = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        media_file,
    ]

    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"Could not read the duration of:\n\n{media_file}")

    try:
        return float(result.stdout.strip())
    except ValueError as error:
        raise RuntimeError(
            f"Could not determine the duration of:\n\n{media_file}"
        ) from error


def read_media_tags(ffprobe: str, media_file: str) -> Dict[str, str]:
    """Metadata tags with upper-case names, {} if they cannot be read.

    Format tags win over stream tags (OGG only has stream tags).
    """
    command = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format_tags:stream_tags",
        "-of", "json",
        media_file,
    ]

    try:
        # FFprobe writes UTF-8, text=True would use the Windows code page
        result = subprocess.run(command, capture_output=True)
        data = json.loads(result.stdout.decode("utf-8", errors="replace"))

        sources = [stream.get("tags", {}) for stream in data.get("streams", [])]
        sources.reverse()  # the first stream wins over later ones
        sources.append(data.get("format", {}).get("tags", {}))

        return {
            name.upper(): str(value)
            for tags in sources
            for name, value in tags.items()
        }
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def decode_audio(ffmpeg: str, media_file: str, sample_rate: int, dtype: Any,
                 error_message: str, max_seconds: Optional[float] = None,
                 allow_empty: bool = False) -> "numpy.ndarray":
    """Read the audio as a mono signal (numpy array of the given dtype).

    Raises RuntimeError(error_message) if FFmpeg fails, or if there is no
    audio and allow_empty is off.
    """
    import numpy as np  # optional, so main.py can start without it

    command = [ffmpeg, "-v", "error"]

    if max_seconds:
        command += ["-t", str(max_seconds)]

    command += [
        "-i", media_file,
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "f32le", "-",
    ]

    result = subprocess.run(command, capture_output=True)

    if result.returncode != 0 or not (result.stdout or allow_empty):
        raise RuntimeError(error_message)

    return np.frombuffer(result.stdout, dtype="<f4").astype(dtype)


def extract_frame(ffmpeg: str, video_file: str, seconds: float,
                  output_png: str, width: int,
                  max_height: Optional[int] = None) -> None:
    """Save a single frame (or an image) as PNG (for the preview).

    With max_height the picture is scaled to fit into width x max_height
    (keeps the aspect ratio), otherwise it is scaled to the given width.
    """
    if max_height:
        scale = (
            f"scale={width}:{max_height}:force_original_aspect_ratio=decrease"
        )
    else:
        scale = f"scale={width}:-2"

    # rgb24: plain 8-bit RGB, which Tk can always display (no 16-bit,
    # palette or transparency surprises).
    scale += ",format=rgb24"

    command = [ffmpeg, "-y", "-loglevel", "error"]

    # No -ss for still images (seconds = 0): with JPG files FFmpeg then
    # produces no picture at all.
    if seconds > 0:
        command += ["-ss", str(seconds)]

    command += [
        "-i", video_file,
        "-frames:v", "1",
        "-vf", scale,
        output_png,
    ]

    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0 or not os.path.isfile(output_png):
        details = (result.stderr or "").strip().splitlines()
        reason = f": {details[-1]}" if details else ""

        raise RuntimeError(
            f"Could not extract a preview frame from the file{reason}"
        )


def get_video_resolution(ffprobe: str, video_file: str) -> Tuple[int, int]:
    """Resolution (width, height) of the first video stream."""
    command = [
        ffprobe,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=s=x:p=0",
        video_file,
    ]

    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError("Could not read video resolution.")

    try:
        # Use the first line only (some files report more than one stream)
        first_line = result.stdout.strip().splitlines()[0]
        width, height = first_line.split("x")[:2]
        return int(width), int(height)
    except Exception as error:
        raise RuntimeError("Could not determine video resolution.") from error