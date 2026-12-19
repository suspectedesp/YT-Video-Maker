"""Erzeugt die drei Medien-Dateien: normales Video, Short-MP3, Short-Video."""

from .config import (
    NORMAL_WIDTH, NORMAL_HEIGHT,
    SHORT_WIDTH, SHORT_HEIGHT,
    VIDEO_CODEC, AUDIO_CODEC,
    CRF, AUDIO_BITRATE,
    SHORT_CROP_POSITION,
)
from .ffmpeg_tools import run_command, get_media_duration, get_video_resolution
from .time_utils import format_time


def create_normal_video(ffmpeg, image_file, audio_file, output_file):
    """1920x1080 Video aus Artwork + kompletter Beat."""
    print("\nCreating 1920x1080 video...")

    video_filter = (
        f"scale={NORMAL_WIDTH}:{NORMAL_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={NORMAL_WIDTH}:{NORMAL_HEIGHT}:(ow-iw)/2:(oh-ih)/2"
    )

    command = [
        ffmpeg, "-y",
        "-loop", "1", "-i", image_file,
        "-i", audio_file,
        "-vf", video_filter,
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

    run_command(command)


def create_short_mp3(ffmpeg, audio_file, output_file, start_time, end_time):
    """Schneidet den gewählten Abschnitt des Beats als MP3 aus."""
    duration = end_time - start_time

    print("\nCreating Short MP3...")
    print(f"Audio: {format_time(start_time)} -> {format_time(end_time)}")
    print(f"Duration: {format_time(duration)}")

    command = [
        ffmpeg, "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", audio_file,
        "-vn",
        "-c:a", "libmp3lame",
        "-b:a", AUDIO_BITRATE,
        output_file,
    ]

    run_command(command)


def build_short_crop_filter(source_width, source_height):
    """Berechnet den FFmpeg-Filter für den 9:16 Ausschnitt."""
    scale_factor = SHORT_HEIGHT / source_height
    scaled_width = source_width * scale_factor
    extra_width = scaled_width - SHORT_WIDTH

    # Quelle ist breit genug -> horizontal croppen
    if extra_width >= 0:
        center_crop_x = extra_width / 2
        crop_x = center_crop_x + SHORT_CROP_POSITION * center_crop_x
        crop_x = max(0, min(crop_x, extra_width))

        return (
            f"scale=-2:{SHORT_HEIGHT},"
            f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:{int(crop_x)}:0"
        )

    # Quelle ist zu schmal -> vertikal croppen
    scale_factor = SHORT_WIDTH / source_width
    scaled_height = source_height * scale_factor
    extra_height = scaled_height - SHORT_HEIGHT
    crop_y = extra_height / 2

    return (
        f"scale={SHORT_WIDTH}:-2,"
        f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:0:{int(crop_y)}"
    )


def create_short_from_mkv(ffmpeg, ffprobe, mkv_file, output_file):
    """1080x1920 Short aus dem kompletten MKV (ohne Ton, kein Trimmen)."""
    mkv_duration = get_media_duration(ffprobe, mkv_file)

    print("\nCreating 1080x1920 Short video...")
    print(f"Using full MKV: 0:00 -> {format_time(mkv_duration)}")
    print(f"Duration: {format_time(mkv_duration)}")

    source_width, source_height = get_video_resolution(ffprobe, mkv_file)
    print(f"Source resolution: {source_width}x{source_height}")

    video_filter = build_short_crop_filter(source_width, source_height)

    print(f"Crop position: {SHORT_CROP_POSITION}")
    print(f"Video filter: {video_filter}")

    # Nur Video, kein MKV-Ton.
    # Die Short-MP3 wird später manuell in DaVinci hinzugefügt.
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

    run_command(command)