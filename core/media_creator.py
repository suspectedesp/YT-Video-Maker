"""Create the media files: thumbnail, normal video, short MP3, short videos."""

import os
import subprocess
from collections import namedtuple
from typing import Optional

from . import config
from .config import (
    NORMAL_WIDTH, NORMAL_HEIGHT,
    SHORT_WIDTH, SHORT_HEIGHT,
    THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT,
    THUMBNAIL_MAX_BYTES,
    VIDEO_CODEC, AUDIO_CODEC,
    CRF, AUDIO_BITRATE,
    STILL_FPS, STILL_PRESET,
    FADE_IN_MS, FADE_OUT_MS,
    SHORT_CROP_POSITION,
)
from .ffmpeg_tools import (
    NO_WINDOW,
    RunControl,
    get_media_duration,
    get_video_resolution,
    run_command,
)
from .time_utils import format_time


# scale_filter:        FFmpeg scaling applied before the crop
# scaled_width/height: video size after scaling (for the preview)
# x, y:                top-left corner of the 9:16 crop in the scaled video
# horizontal:          True = crop slides sideways (position applies),
#                      False = source too narrow, crops top/bottom instead
ShortCrop = namedtuple(
    "ShortCrop",
    "scale_filter scaled_width scaled_height x y horizontal",
)


def build_fade_filter(duration: float) -> Optional[str]:
    """FFmpeg audio filter for fade in/out, or None if both are off.

    If the clip is too short for both fades, they are scaled down
    proportionally (together at most half the clip length).
    """
    fade_in = max(0.0, FADE_IN_MS / 1000.0)
    fade_out = max(0.0, FADE_OUT_MS / 1000.0)

    if fade_in == 0 and fade_out == 0:
        return None

    total = fade_in + fade_out
    limit = duration / 2

    if total > limit:
        factor = limit / total
        fade_in *= factor
        fade_out *= factor

    filters = []

    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in:.4f}")

    if fade_out > 0:
        filters.append(
            f"afade=t=out:st={duration - fade_out:.4f}:d={fade_out:.4f}"
        )

    return ",".join(filters)


def create_thumbnail(ffmpeg: str, image_file: str, output_file: str) -> None:
    """1280x720 JPG thumbnail from the artwork, under the YouTube size limit.

    Starts at high quality and lowers it step by step until the file is
    smaller than THUMBNAIL_MAX_BYTES.
    """
    print(f"\nCreating {THUMBNAIL_WIDTH}x{THUMBNAIL_HEIGHT} thumbnail...")

    if config.THUMBNAIL_MODE == "fill":
        video_filter = (
            f"scale={THUMBNAIL_WIDTH}:{THUMBNAIL_HEIGHT}"
            ":force_original_aspect_ratio=increase,"
            f"crop={THUMBNAIL_WIDTH}:{THUMBNAIL_HEIGHT}"
        )
    else:
        video_filter = (
            f"scale={THUMBNAIL_WIDTH}:{THUMBNAIL_HEIGHT}"
            ":force_original_aspect_ratio=decrease,"
            f"pad={THUMBNAIL_WIDTH}:{THUMBNAIL_HEIGHT}:(ow-iw)/2:(oh-ih)/2"
        )

    # -q:v for JPG: 2 = best, 31 = worst
    for quality in (2, 4, 6, 8, 11, 15, 20, 25, 31):
        command = [
            ffmpeg, "-y",
            "-loglevel", "error",
            "-i", image_file,
            "-vf", video_filter,
            "-frames:v", "1",
            "-q:v", str(quality),
            "-pix_fmt", "yuvj420p",
            output_file,
        ]

        result = subprocess.run(
            command, capture_output=True, text=True, creationflags=NO_WINDOW,
        )

        if result.returncode != 0 or not os.path.isfile(output_file):
            raise RuntimeError(
                "Could not create the thumbnail.\n\n" + result.stderr.strip()
            )

        size = os.path.getsize(output_file)

        if size <= THUMBNAIL_MAX_BYTES:
            print(f"Thumbnail size: {size / 1024:.0f} KB (quality {quality})")
            return

    raise RuntimeError(
        "The thumbnail is larger than 2 MB even at the lowest quality."
    )


def create_normal_video(ffmpeg: str, image_file: str, audio_file: str,
                        output_file: str, duration: Optional[float] = None,
                        control: Optional[RunControl] = None) -> None:
    """1920x1080 video from artwork + the full beat.

    duration: length of the beat (seconds), only used for the progress
    """
    print("\nCreating 1920x1080 video...")
    print(f"Still image at {STILL_FPS:g} fps ({STILL_PRESET})")

    video_filter = (
        f"scale={NORMAL_WIDTH}:{NORMAL_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={NORMAL_WIDTH}:{NORMAL_HEIGHT}:(ow-iw)/2:(oh-ih)/2"
    )

    command = [
        ffmpeg, "-y",
        # -framerate is the frame rate of the looped image = of the video
        "-loop", "1", "-framerate", str(STILL_FPS), "-i", image_file,
        "-i", audio_file,
        # Explicit streams: the picture always comes from the artwork, even
        # if the audio file has its own embedded cover image.
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", video_filter,
        "-c:v", VIDEO_CODEC,
        "-tune", "stillimage",
        "-preset", STILL_PRESET,
        "-crf", str(CRF),
        "-c:a", AUDIO_CODEC,
        "-b:a", AUDIO_BITRATE,
        "-pix_fmt", "yuv420p",
        "-shortest",
        "-movflags", "+faststart",
        output_file,
    ]

    run_command(command, duration, control)


def create_short_mp3(ffmpeg: str, audio_file: str, output_file: str,
                     start_time: float, end_time: float,
                     control: Optional[RunControl] = None) -> None:
    """Cut the chosen section of the beat as MP3."""
    duration = end_time - start_time

    print("\nCreating Short MP3...")
    print(f"Audio: {format_time(start_time)} -> {format_time(end_time)}")
    print(f"Duration: {format_time(duration)}")

    fade_filter = build_fade_filter(duration)

    command = [
        ffmpeg, "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", audio_file,
        "-vn",
    ]

    if fade_filter:
        print(f"Fade: {FADE_IN_MS} ms in / {FADE_OUT_MS} ms out")
        command += ["-af", fade_filter]

    command += [
        "-c:a", "libmp3lame",
        "-b:a", AUDIO_BITRATE,
        output_file,
    ]

    run_command(command, duration, control)


def get_short_crop(source_width: int, source_height: int,
                   crop_position: float = SHORT_CROP_POSITION) -> ShortCrop:
    """Compute the 9:16 crop (used for both preview and rendering)."""
    scaled_width = source_width * SHORT_HEIGHT / source_height

    # scale=-2:... rounds the width to an even number. Use the rounded-down
    # value so the crop never goes past the edge.
    usable_width = int(scaled_width) // 2 * 2
    extra_width = usable_width - SHORT_WIDTH

    # Source is wide enough -> crop horizontally
    if extra_width >= 0:
        center_x = extra_width / 2
        crop_x = center_x + crop_position * center_x
        crop_x = int(max(0, min(crop_x, extra_width)))

        return ShortCrop(
            f"scale=-2:{SHORT_HEIGHT}",
            scaled_width, SHORT_HEIGHT,
            crop_x, 0,
            True,
        )

    # Source too narrow -> crop vertically (always centered)
    scaled_height = source_height * SHORT_WIDTH / source_width
    usable_height = int(scaled_height) // 2 * 2
    extra_height = max(0, usable_height - SHORT_HEIGHT)
    crop_y = extra_height // 2

    return ShortCrop(
        f"scale={SHORT_WIDTH}:-2",
        SHORT_WIDTH, scaled_height,
        0, crop_y,
        False,
    )


def build_short_crop_filter(source_width: int, source_height: int,
                            crop_position: float = SHORT_CROP_POSITION) -> str:
    """The complete FFmpeg filter for the short."""
    crop = get_short_crop(source_width, source_height, crop_position)

    return (
        f"{crop.scale_filter},"
        f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:{crop.x}:{crop.y}"
    )


def create_synced_short(ffmpeg: str, ffprobe: str, mkv_file: str,
                        audio_file: str, output_file: str,
                        video_start: float, audio_start: float,
                        duration: float,
                        crop_position: float = SHORT_CROP_POSITION,
                        control: Optional[RunControl] = None) -> None:
    """1080x1920 short cut to the beat section, WITH beat audio.

    video_start: start time in the MKV (seconds)
    audio_start: start time in the beat (seconds) = start of the chosen bar
    duration:    length of the section (seconds)
    """
    print("\nCreating synced 1080x1920 Short video (with beat audio)...")
    print(f"Video: {format_time(video_start)} -> {format_time(video_start + duration)}")
    print(f"Audio: {format_time(audio_start)} -> {format_time(audio_start + duration)}")

    source_width, source_height = get_video_resolution(ffprobe, mkv_file)

    video_filter = build_short_crop_filter(
        source_width, source_height, crop_position
    )

    fade_filter = build_fade_filter(duration)

    # Audio comes directly from the beat file (not the MKV).
    command = [
        ffmpeg, "-y",
        "-ss", str(video_start), "-t", str(duration), "-i", mkv_file,
        "-ss", str(audio_start), "-t", str(duration), "-i", audio_file,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", video_filter,
    ]

    if fade_filter:
        command += ["-af", fade_filter]

    command += [
        "-c:v", VIDEO_CODEC,
        "-preset", "medium",
        "-crf", str(CRF),
        "-c:a", AUDIO_CODEC,
        "-b:a", AUDIO_BITRATE,
        "-pix_fmt", "yuv420p",
        "-shortest",
        "-movflags", "+faststart",
        output_file,
    ]

    run_command(command, duration, control)


def create_short_from_mkv(ffmpeg: str, ffprobe: str, mkv_file: str,
                          output_file: str,
                          crop_position: float = SHORT_CROP_POSITION,
                          control: Optional[RunControl] = None) -> None:
    """1080x1920 short from the full MKV (no audio, no trimming)."""
    mkv_duration = get_media_duration(ffprobe, mkv_file)

    print("\nCreating 1080x1920 Short video...")
    print(f"Using full MKV: 0:00 -> {format_time(mkv_duration)}")
    print(f"Duration: {format_time(mkv_duration)}")

    source_width, source_height = get_video_resolution(ffprobe, mkv_file)
    print(f"Source resolution: {source_width}x{source_height}")

    video_filter = build_short_crop_filter(
        source_width, source_height, crop_position
    )

    print(f"Crop position: {crop_position}")
    print(f"Video filter: {video_filter}")

    # Video only, no MKV audio. The Short MP3 is added manually in DaVinci later.
    command = [
        ffmpeg, "-y",
        "-i", mkv_file,
        "-vf", video_filter,
        "-an",
        "-c:v", VIDEO_CODEC,
        "-preset", "medium",
        "-crf", str(CRF),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        output_file,
    ]

    run_command(command, mkv_duration, control)