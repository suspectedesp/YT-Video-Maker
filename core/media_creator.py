"""Erzeugt die drei Medien-Dateien: normales Video, Short-MP3, Short-Video."""

from collections import namedtuple

from .config import (
    NORMAL_WIDTH, NORMAL_HEIGHT,
    SHORT_WIDTH, SHORT_HEIGHT,
    VIDEO_CODEC, AUDIO_CODEC,
    CRF, AUDIO_BITRATE,
    FADE_IN_MS, FADE_OUT_MS,
    SHORT_CROP_POSITION,
)
from .ffmpeg_tools import run_command, get_media_duration, get_video_resolution
from .time_utils import format_time


# scale_filter:  FFmpeg-Skalierung vor dem Crop
# scaled_width/height: Größe des Videos nach der Skalierung (für die Vorschau)
# x, y:          linke obere Ecke des 9:16 Ausschnitts im skalierten Video
# horizontal:    True = Ausschnitt wird seitlich verschoben (Position wirkt),
#                False = Quelle ist zu schmal, es wird oben/unten gecroppt
ShortCrop = namedtuple(
    "ShortCrop",
    "scale_filter scaled_width scaled_height x y horizontal",
)


def build_fade_filter(duration):
    """FFmpeg-Audiofilter für Ein- und Ausblenden, oder None wenn beides aus ist.

    Ist der Ausschnitt zu kurz für beide Fades, werden sie gleichmäßig
    verkleinert (zusammen höchstens die halbe Länge).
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

    run_command(command)


def get_short_crop(source_width, source_height, crop_position=SHORT_CROP_POSITION):
    """Berechnet den 9:16 Ausschnitt (wird für Vorschau UND Rendering benutzt)."""
    scaled_width = source_width * SHORT_HEIGHT / source_height

    # scale=-2:... rundet die Breite auf eine gerade Zahl.
    # Wir rechnen mit dem abgerundeten Wert, damit der Crop nie über den Rand geht.
    usable_width = int(scaled_width) // 2 * 2
    extra_width = usable_width - SHORT_WIDTH

    # Quelle ist breit genug -> horizontal croppen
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

    # Quelle ist zu schmal -> vertikal croppen (immer mittig)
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


def build_short_crop_filter(source_width, source_height, crop_position=SHORT_CROP_POSITION):
    """Der komplette FFmpeg-Filter für den Short."""
    crop = get_short_crop(source_width, source_height, crop_position)

    return (
        f"{crop.scale_filter},"
        f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:{crop.x}:{crop.y}"
    )


def create_synced_short(ffmpeg, ffprobe, mkv_file, audio_file, output_file,
                        video_start, audio_start, duration,
                        crop_position=SHORT_CROP_POSITION):
    """1080x1920 Short, zugeschnitten auf den Beat-Ausschnitt, MIT Beat-Ton.

    video_start: Startzeit im MKV (Sekunden)
    audio_start: Startzeit im Beat (Sekunden) = Anfang des gewählten Bars
    duration:    Länge des Ausschnitts (Sekunden)
    """
    print("\nCreating synced 1080x1920 Short video (with beat audio)...")
    print(f"Video: {format_time(video_start)} -> {format_time(video_start + duration)}")
    print(f"Audio: {format_time(audio_start)} -> {format_time(audio_start + duration)}")

    source_width, source_height = get_video_resolution(ffprobe, mkv_file)

    video_filter = build_short_crop_filter(
        source_width, source_height, crop_position
    )

    fade_filter = build_fade_filter(duration)

    # Der Ton kommt direkt aus der Beat-Datei (nicht aus dem MKV).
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

    run_command(command)


def create_short_from_mkv(ffmpeg, ffprobe, mkv_file, output_file,
                          crop_position=SHORT_CROP_POSITION):
    """1080x1920 Short aus dem kompletten MKV (ohne Ton, kein Trimmen)."""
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