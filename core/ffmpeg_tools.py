"""FFmpeg / FFprobe: Programme finden, ausführen und Mediendaten auslesen."""

import os
import subprocess

from .config import BASE_FOLDER


def find_ffmpeg():
    """Sucht ffmpeg/ffprobe zuerst neben dem Skript, dann im PATH.

    Gibt (ffmpeg, ffprobe) zurück, oder (None, None) wenn nichts gefunden wurde.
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
    """Führt einen FFmpeg-Befehl aus und wirft einen Fehler, falls er fehlschlägt."""
    print("\nRunning FFmpeg...")

    result = subprocess.run(command)

    if result.returncode != 0:
        raise RuntimeError("FFmpeg returned an error.")


def get_media_duration(ffprobe, media_file):
    """Länge einer Audio-/Videodatei in Sekunden."""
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


def extract_frame(ffmpeg, video_file, seconds, output_png, width):
    """Speichert ein einzelnes Bild aus dem Video als PNG (für die Vorschau)."""
    command = [
        ffmpeg, "-y",
        "-loglevel", "error",
        "-ss", str(seconds),
        "-i", video_file,
        "-frames:v", "1",
        "-vf", f"scale={width}:-2",
        output_png,
    ]

    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0 or not os.path.isfile(output_png):
        raise RuntimeError("Could not extract a preview frame from the video.")


def get_video_resolution(ffprobe, video_file):
    """Auflösung (Breite, Höhe) der ersten Videospur."""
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
        width, height = result.stdout.strip().split("x")
        return int(width), int(height)
    except Exception:
        raise RuntimeError("Could not determine video resolution.")