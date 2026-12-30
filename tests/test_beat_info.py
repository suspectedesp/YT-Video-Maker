import os
import tempfile
import unittest
from unittest import mock

from core import beat_info, config


class GetBeatInfoTest(unittest.TestCase):

    def test_supported_formats(self):
        cases = {
            "Dark Trap 140 Fmin.mp3": ("Dark Trap", 140, "Fmin"),
            "MyBeat Fmin 140.mp3": ("MyBeat", 140, "Fmin"),
            "MyBeat 140bpm Fmin.mp3": ("MyBeat", 140, "Fmin"),
            "MyBeat Fmin 140bpm.mp3": ("MyBeat", 140, "Fmin"),
            "MyBeat 140 BPM Fmin.mp3": ("MyBeat", 140, "Fmin"),
            "MyBeat Fmin 140 bpm.mp3": ("MyBeat", 140, "Fmin"),
        }

        for file_name, expected in cases.items():
            with self.subTest(file_name):
                self.assertEqual(beat_info.get_beat_info(file_name), expected)

    def test_missing_info_raises(self):
        with self.assertRaises(ValueError):
            beat_info.get_beat_info("MyBeat.mp3")

    def test_other_numbers_are_no_bpm(self):
        for file_name in ("Beat Pack 2 final.mp3", "Dark 2024 Fmin.mp3"):
            with self.subTest(file_name), self.assertRaises(ValueError):
                beat_info.get_beat_info(file_name)


class ReadTextFileTest(unittest.TestCase):

    def test_encodings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shorts.txt")

            for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
                with self.subTest(encoding):
                    with open(path, "wb") as file:
                        file.write("0:00 F\u00fcr\r\n".encode(encoding))

                    self.assertEqual(
                        beat_info.read_text_file(path), "0:00 F\u00fcr\n"
                    )


class YoutubeTextTest(unittest.TestCase):

    def test_beatname_is_replaced_in_all_parts(self):
        with mock.patch.multiple(
            config,
            BEFORE_TIMESTAMPS="\nBEATNAME before\n",
            AFTER_TIMESTAMPS="\nafter BEATNAME\n",
        ):
            text = beat_info.build_youtube_text("0:00 BEATNAME\n", "Dark Trap")

        self.assertEqual(
            text, "Dark Trap before\n\n0:00 Dark Trap\n\nafter Dark Trap\n"
        )

    def test_empty_parts_are_skipped(self):
        with mock.patch.multiple(
            config, BEFORE_TIMESTAMPS="", AFTER_TIMESTAMPS=" \n"
        ):
            self.assertEqual(beat_info.build_youtube_text("0:00", "X"), "0:00\n")


@mock.patch.multiple(
    beat_info, YOUTUBE_MAX_DESCRIPTION=20, YOUTUBE_MAX_HASHTAGS=2
)
class CheckYoutubeTextTest(unittest.TestCase):

    def test_text_at_the_limits_is_fine(self):
        self.assertEqual(beat_info.check_youtube_text("x" * 20), [])
        self.assertEqual(beat_info.check_youtube_text("#a #b"), [])

    def test_too_long(self):
        warnings = beat_info.check_youtube_text("x" * 21)

        self.assertEqual(len(warnings), 1)
        self.assertIn("21 characters", warnings[0])

    def test_too_many_hashtags(self):
        warnings = beat_info.check_youtube_text("#a #b #c")

        self.assertEqual(len(warnings), 1)
        self.assertIn("3 hashtags", warnings[0])

    def test_angle_brackets(self):
        warnings = beat_info.check_youtube_text("a < b > c")

        self.assertEqual(len(warnings), 1)
        self.assertIn("< and >", warnings[0])


if __name__ == "__main__":
    unittest.main()
