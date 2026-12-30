import contextlib
import io
import subprocess
import unittest
from unittest import mock

from core import config, media_creator

# Fixed values, so that personal changes in config.py do not break the tests
CONFIG = {
    "NORMAL_WIDTH": 1920, "NORMAL_HEIGHT": 1080,
    "SHORT_WIDTH": 1080, "SHORT_HEIGHT": 1920,
    "THUMBNAIL_WIDTH": 1280, "THUMBNAIL_HEIGHT": 720,
    "THUMBNAIL_MAX_BYTES": 2 * 1024 * 1024,
    "VIDEO_CODEC": "libx264", "AUDIO_CODEC": "aac",
    "CRF": 18, "AUDIO_BITRATE": "320k",
    "STILL_FPS": 2, "STILL_PRESET": "veryfast",
    "FADE_IN_MS": 30, "FADE_OUT_MS": 30,
}

SHORT_FILTER = "scale=-2:1920,crop=1080:1920:1166:0"


class FakeSubprocess:
    """Records all FFmpeg commands and answers the FFprobe questions."""

    def __init__(self):
        self.commands = []

    def run(self, command, **kwargs):
        if command[0] == "ffprobe":
            is_duration = "format=duration" in command
            size = '{"streams": [{"width": 1920, "height": 1080}]}'
            stdout = "60.0\n" if is_duration else size
        else:
            self.commands.append(command)
            stdout = ""

        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")


class MediaCreatorTest(unittest.TestCase):

    def setUp(self):
        self.fake = FakeSubprocess()

        for patcher in (
            mock.patch.multiple(media_creator, **CONFIG),
            mock.patch.object(config, "THUMBNAIL_MODE", "fit"),
            mock.patch("subprocess.run", self.fake.run),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)


class ResolutionTest(unittest.TestCase):

    def test_rotation(self):
        size = '"width": 1920, "height": 1080'

        for extra, expected in (
            ("", (1920, 1080)),
            (', "side_data_list": [{"rotation": -90}]', (1080, 1920)),
            (', "side_data_list": [{"rotation": 180}]', (1920, 1080)),
            (', "side_data_list": [{}]', (1920, 1080)),
            (', "tags": {"rotate": "90"}', (1080, 1920)),
        ):
            stdout = '{"streams": [{' + size + extra + '}]}'
            result = subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")

            with self.subTest(extra), \
                    mock.patch("subprocess.run", return_value=result):
                self.assertEqual(
                    media_creator.get_video_resolution("ffprobe", "a.mp4"),
                    expected,
                )


class ShortCropTest(MediaCreatorTest):

    def test_wide_source_is_cropped_horizontally(self):
        for position, x in ((-1, 0), (0, 1166), (1, 2332)):
            with self.subTest(position):
                crop = media_creator.get_short_crop(1920, 1080, position)
                self.assertEqual((crop.x, crop.y, crop.horizontal), (x, 0, True))

    def test_narrow_source_is_cropped_vertically(self):
        crop = media_creator.get_short_crop(1080, 2400, 0)

        self.assertEqual((crop.x, crop.y, crop.horizontal), (0, 240, False))


class FadeFilterTest(MediaCreatorTest):

    def test_normal_length(self):
        self.assertEqual(
            media_creator.build_fade_filter(10),
            "afade=t=in:st=0:d=0.0300,afade=t=out:st=9.9700:d=0.0300",
        )

    def test_fades_are_shortened_for_short_clips(self):
        self.assertEqual(
            media_creator.build_fade_filter(0.04),
            "afade=t=in:st=0:d=0.0100,afade=t=out:st=0.0300:d=0.0100",
        )

    def test_off(self):
        with mock.patch.multiple(media_creator, FADE_IN_MS=0, FADE_OUT_MS=0):
            self.assertIsNone(media_creator.build_fade_filter(10))


class CommandTest(MediaCreatorTest):

    def thumbnail_command(self, video_filter, quality):
        return [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", "art.png",
            "-vf", video_filter,
            "-frames:v", "1", "-q:v", quality, "-pix_fmt", "yuvj420p",
            "out.jpg",
        ]

    def test_thumbnail_fit(self):
        with mock.patch("os.path.isfile", return_value=True), \
                mock.patch("os.path.getsize", return_value=1000):
            media_creator.create_thumbnail("ffmpeg", "art.png", "out.jpg")

        video_filter = (
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2"
        )

        self.assertEqual(
            self.fake.commands, [self.thumbnail_command(video_filter, "2")]
        )

    def test_thumbnail_fill_lowers_the_quality(self):
        sizes = [3 * 1024 * 1024, 1000]

        with mock.patch.object(config, "THUMBNAIL_MODE", "fill"), \
                mock.patch("os.path.isfile", return_value=True), \
                mock.patch("os.path.getsize", side_effect=sizes):
            media_creator.create_thumbnail("ffmpeg", "art.png", "out.jpg")

        video_filter = (
            "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720"
        )

        self.assertEqual(self.fake.commands, [
            self.thumbnail_command(video_filter, "2"),
            self.thumbnail_command(video_filter, "4"),
        ])

    def test_normal_video(self):
        media_creator.create_normal_video(
            "ffmpeg", "art.png", "beat.mp3", "out.mp4"
        )

        self.assertEqual(self.fake.commands, [[
            "ffmpeg", "-y",
            "-loop", "1", "-framerate", "2", "-i", "art.png",
            "-i", "beat.mp3",
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf",
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
            "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast",
            "-crf", "18",
            "-c:a", "aac", "-b:a", "320k",
            "-pix_fmt", "yuv420p",
            "-shortest", "-movflags", "+faststart",
            "out.mp4",
        ]])

    def test_short_mp3(self):
        media_creator.create_short_mp3(
            "ffmpeg", "beat.mp3", "out.mp3", 16.0, 26.0
        )

        self.assertEqual(self.fake.commands, [[
            "ffmpeg", "-y",
            "-ss", "16.0", "-t", "10.0", "-i", "beat.mp3",
            "-vn",
            "-af", "afade=t=in:st=0:d=0.0300,afade=t=out:st=9.9700:d=0.0300",
            "-c:a", "libmp3lame", "-b:a", "320k",
            "out.mp3",
        ]])

    def test_synced_short(self):
        media_creator.create_synced_short(
            "ffmpeg", "ffprobe", "rec.mkv", "beat.mp3", "out.mp4",
            2.5, 16.0, 10.0, 0.0,
        )

        self.assertEqual(self.fake.commands, [[
            "ffmpeg", "-y",
            "-ss", "2.5", "-t", "10.0", "-i", "rec.mkv",
            "-ss", "16.0", "-t", "10.0", "-i", "beat.mp3",
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", SHORT_FILTER,
            "-af", "afade=t=in:st=0:d=0.0300,afade=t=out:st=9.9700:d=0.0300",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "320k",
            "-pix_fmt", "yuv420p",
            "-shortest", "-movflags", "+faststart",
            "out.mp4",
        ]])

    def test_short_from_mkv(self):
        media_creator.create_short_from_mkv(
            "ffmpeg", "ffprobe", "rec.mkv", "out.mp4", 0.0
        )

        self.assertEqual(self.fake.commands, [[
            "ffmpeg", "-y",
            "-i", "rec.mkv",
            "-vf", SHORT_FILTER,
            "-an",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "out.mp4",
        ]])


if __name__ == "__main__":
    unittest.main()
