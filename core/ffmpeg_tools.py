"""FFmpeg / FFprobe: locate the programs, run them and read media data."""

import os
import subprocess

from .config import BASE_FOLDER


def find_ffmpeg():
    """Look for ffmpeg/ffprobe next to the script first, then in PATH.

    Returns (ffmpeg, ffprobe), or (None, None) if nothing was found.
    """
    local_ffmpeg = os.path.join(BASE_FOLDER, "ffmpeg.exe")
    local_ffprobe = os.path.join(BASE_FOLDER, "ffprobe.exe")

    if os.path.isfile(local_ffmpeg) and os.path.isfile(local_ffprobe):
        return local_ffmpeg, local_ffprobe

    try:
        ffmpeg = subprocess.run(["where", "ffmpeg"], capture_output=True, text=True)
        ffprobe = subprocess.run(["where", "ffprobe"], capture_output=True, text=True)

        if ffmpeg.returncode == 0 and ffprobe.returncode == 0:
            ffmpeg_path = ffmpeg.stdout.strip().splitlines()[0]
            ffprobe_path = ffprobe.stdout.strip().splitlines()[0]
            return ffmpeg_path, ffprobe_path
    except Exception:
        pass

    return None, None


def run_command(command):
    """Run an FFmpeg command and raise an error if it fails."""
    print("\nRunning FFmpeg...")

    result = subprocess.run(command)

    if result.returncode != 0:
        raise RuntimeError("FFmpeg returned an error.")


def get_media_duration(ffprobe, media_file):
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
    except ValueError:
        raise RuntimeError(f"Could not determine the duration of:\n\n{media_file}")


def extract_frame(ffmpeg, video_file, seconds, output_png, width,
                  max_height=None):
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


def get_video_resolution(ffprobe, video_file):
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
    except Exception:
        raise RuntimeError("Could not determine video resolution.")