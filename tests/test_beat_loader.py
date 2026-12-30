import os
import tempfile
import unittest
from unittest import mock

from core import beat_loader
from core.auto_beat_info import BeatInfoError, resolve_values
from core.file_finder import describe_file

SUGGESTION = {"bpm": 128.0, "key": "Cmin"}


class ResolveValuesTest(unittest.TestCase):

    def test_unchanged_values_from_the_file_name_stay_valid(self):
        # Neither the BPM limits nor the key format apply to file names
        known = (320, "F#")
        self.assertEqual(resolve_values("320", "F#", known), known)
        self.assertEqual(resolve_values(" 320 ", "F# ", known), known)

    def test_other_values_are_checked(self):
        with self.assertRaises(ValueError):
            resolve_values("320", "Fmin", known=None)

        with self.assertRaises(ValueError):
            resolve_values("310", "F#", known=(320, "F#"))

    def test_changed_values_are_normalized(self):
        self.assertEqual(
            resolve_values("87,5", "Bbm", known=(174, "Fmin")), (87.5, "A#min")
        )


class LoadBeatTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

        self.image = self.create("cover.png")
        self.video = self.create("take.mkv")

    def create(self, name):
        path = os.path.join(self.folder, name)

        with open(path, "w") as file:
            file.write("x")  # empty files are not suggested

        return path

    def load(self, name, auto_find=True, shorts_file=None, **suggest):
        with mock.patch.multiple(
            beat_loader,
            AUTO_FIND_FILES=auto_find,
            get_media_duration=mock.Mock(return_value=60.0),
            suggest_beat_info=mock.Mock(**suggest),
            locate_shorts_file=mock.Mock(return_value=shorts_file),
        ):
            beat = beat_loader.load_beat(
                "ffmpeg", "ffprobe", os.path.join(self.folder, name)
            )
            self.suggest_called = beat_loader.suggest_beat_info.called

        return beat

    def test_values_in_the_file_name(self):
        beat = self.load("Dark Trap 140 Fmin.mp3")

        self.assertFalse(self.suggest_called)
        self.assertEqual((beat.name, beat.known), ("Dark Trap", (140, "Fmin")))
        self.assertEqual((beat.suggestion, beat.note), (None, None))
        self.assertEqual(beat.duration, 60.0)
        self.assertIsNone(beat.shorts_file)
        self.assertEqual((beat.images, beat.videos), ([self.image], [self.video]))

    def test_values_are_suggested(self):
        beat = self.load("Dark Trap.mp3", return_value=SUGGESTION)

        self.assertEqual(beat.name, "Dark Trap")
        self.assertEqual((beat.known, beat.note), (None, None))
        self.assertEqual(beat.suggestion, SUGGESTION)

    def test_nothing_detected_is_not_an_error(self):
        beat = self.load("Dark Trap.mp3", side_effect=BeatInfoError("no numpy"))

        self.assertEqual((beat.known, beat.suggestion), (None, None))
        self.assertEqual(beat.note, "no numpy")
        self.assertEqual(beat.images, [self.image])

    def test_search_can_be_switched_off(self):
        beat = self.load("Dark Trap 140 Fmin.mp3", auto_find=False)

        self.assertEqual((beat.images, beat.videos), ([], []))

    def test_other_text_files_without_a_shorts_file(self):
        text = self.create("template.txt")
        name = "Dark Trap 140 Fmin.mp3"

        self.assertEqual(self.load(name).text_files, [text])
        self.assertEqual(self.load(name, shorts_file="shorts.txt").text_files, [])
        self.assertEqual(self.load(name, auto_find=False).text_files, [])

    def test_unreadable_audio(self):
        with mock.patch.object(
            beat_loader, "get_media_duration", side_effect=RuntimeError
        ), self.assertRaises(RuntimeError):
            beat_loader.load_beat("ffmpeg", "ffprobe", "Dark Trap 140 Fmin.mp3")


class DescribeFileTest(unittest.TestCase):

    def describe(self, kind, duration):
        with mock.patch.multiple(
            "core.file_finder",
            get_video_resolution=mock.Mock(return_value=(1920, 1080)),
            get_media_duration=mock.Mock(side_effect=duration),
        ), mock.patch("os.path.getsize", return_value=2048):
            return describe_file("ffprobe", kind, "folder/take.mkv")

    def test_info_line_and_preview_time(self):
        self.assertEqual(
            self.describe("video", [90.0]),
            ("take.mkv   |   1920x1080   |   1:30.00   |   2.0 KB", 45.0),
        )
        self.assertEqual(
            self.describe("video", RuntimeError),
            ("take.mkv   |   1920x1080   |   2.0 KB", 0),
        )
        self.assertEqual(
            self.describe("image", AssertionError),
            ("take.mkv   |   1920x1080   |   2.0 KB", 0),
        )


if __name__ == "__main__":
    unittest.main()
