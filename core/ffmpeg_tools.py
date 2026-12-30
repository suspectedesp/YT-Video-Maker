"""FFmpeg / FFprobe: locate the programs, run them and read media data."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from typing import IO, TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

from .config import BASE_FOLDER, CORE_FOLDER

if TYPE_CHECKING:
    import numpy


# Without this, Windows opens a console window for every command if the
# program itself has none. The flag only exists on Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class RenderCancelled(Exception):
    """The user cancelled the rendering."""


@dataclass
class RunControl:
    """Lets another thread follow and cancel a running FFmpeg command.

    on_progress is called with 0.0 to 1.0, in the thread that runs FFmpeg.
    A cancelled parent cancels this control as well, but not the reverse.
    """

    on_progress: Callable[[float], None] = lambda fraction: None
    cancelled: threading.Event = field(default_factory=threading.Event)
    parent: Optional["RunControl"] = None

    def check(self) -> None:
        """Raise RenderCancelled if this control or its parent is cancelled."""
        if self.cancelled.is_set():
            raise RenderCancelled()

        if self.parent is not None:
            self.parent.check()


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


def parse_progress(line: str, duration: Optional[float]) -> Optional[float]:
    """Read one line of FFmpeg's -progress output.

    Returns 0.0 to 1.0, or None if the line says nothing about the progress
    or the duration is unknown.
    """
    name, _, value = line.strip().partition("=")

    if name != "out_time_us" or not duration:
        return None

    try:
        seconds = int(value) / 1000000
    except ValueError:  # "N/A" before the first frame
        return None

    return max(0.0, min(seconds / duration, 1.0))


def run_command(command: List[str], duration: Optional[float] = None,
                control: Optional[RunControl] = None) -> None:
    """Run an FFmpeg command and raise an error if it fails.

    With control, the progress is reported and the command can be cancelled
    (RenderCancelled). The output file must be the last argument: FFmpeg
    writes to a temporary file next to it, which only replaces it when
    everything worked. duration is the length of the output in seconds,
    without it only the end is reported.
    """
    if control is not None:
        control.check()

    print("\nRunning FFmpeg...")

    if control is not None:
        run_with_control(command, duration, control)
        return

    result = subprocess.run(command)

    if result.returncode != 0:
        raise RuntimeError("FFmpeg returned an error.")


def run_with_control(command: List[str], duration: Optional[float],
                     control: RunControl) -> None:
    output_file = command[-1]
    base, extension = os.path.splitext(output_file)
    part_file = f"{base}.part{extension}"  # FFmpeg needs the extension

    command = [
        command[0], "-progress", "pipe:1", "-nostats", "-v", "error",
    ] + command[1:-1] + [part_file]

    # The errors go to a file: FFmpeg would block on a second pipe that
    # nobody empties.
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
            creationflags=NO_WINDOW,
        )

        try:
            for line in process.stdout:
                fraction = parse_progress(line.decode("ascii", "replace"), duration)

                if fraction is not None:
                    control.on_progress(fraction)

                control.check()

            process.wait()

        except BaseException:
            process.kill()
            process.wait()  # Windows cannot delete a file that is still open
            remove_file(part_file)
            raise

        finally:
            process.stdout.close()

        if process.returncode != 0:
            remove_file(part_file)
            raise RuntimeError(last_line(errors) or "FFmpeg returned an error.")

    try:
        os.replace(part_file, output_file)
    except OSError as error:
        remove_file(part_file)
        raise RuntimeError(
            f"Could not replace {os.path.basename(output_file)}. "
            "Is it open in another program?"
        ) from error

    control.on_progress(1.0)


def remove_file(path: str) -> None:
    try:
        os.remove(path)
    except OSError as error:
        if os.path.exists(path):
            print(f"Could not delete the unfinished file: {error}")


def last_line(file: IO[bytes]) -> str:
    file.seek(0)
    lines = file.read().decode("utf-8", errors="replace").strip().splitlines()

    return lines[-1] if lines else ""


def get_media_duration(ffprobe: str, media_file: str) -> float:
    """Length of an audio/video file in seconds."""
    command = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        media_file,
    ]

    result = subprocess.run(
        command, capture_output=True, text=True, creationflags=NO_WINDOW,
    )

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
        result = subprocess.run(command, capture_output=True, creationflags=NO_WINDOW)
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

    result = subprocess.run(command, capture_output=True, creationflags=NO_WINDOW)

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

    result = subprocess.run(
        command, capture_output=True, text=True, creationflags=NO_WINDOW,
    )

    if result.returncode != 0 or not os.path.isfile(output_png):
        details = (result.stderr or "").strip().splitlines()
        reason = f": {details[-1]}" if details else ""

        raise RuntimeError(
            f"Could not extract a preview frame from the file{reason}"
        )


def get_video_resolution(ffprobe: str, video_file: str) -> Tuple[int, int]:
    """Resolution (width, height) of the first video stream, as displayed.

    Phones store upright videos sideways, with a rotation that FFmpeg applies
    before all filters.
    """
    command = [
        ffprobe,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=width,height:stream_side_data=rotation:stream_tags=rotate",
        "-of", "json",
        video_file,
    ]

    result = subprocess.run(
        command, capture_output=True, text=True, creationflags=NO_WINDOW,
    )

    if result.returncode != 0:
        raise RuntimeError("Could not read video resolution.")

    try:
        stream = json.loads(result.stdout)["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])

        # Older FFmpeg versions only have the tag
        rotation = stream.get("tags", {}).get("rotate", 0)

        for side_data in stream.get("side_data_list", []):
            rotation = side_data.get("rotation", rotation)

        if round(float(rotation)) % 180 == 90:
            return height, width

        return width, height
    except Exception as error:
        raise RuntimeError("Could not determine video resolution.") from error