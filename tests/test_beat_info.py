import unittest
from unittest import mock

from core import beat_info


class GetBeatInfoTest(unittest.TestCase):

    def test_supported_formats(self):
        cases = {
            "Dark Trap 140 Fmin.mp3": ("Dark Trap", 140, "Fmin"),
            "MyBeat Fmin 140.mp3": ("MyBeat", 140, "Fmin"),
            "MyBeat 140bpm Fmin.mp3": ("MyBeat", 140, "Fmin"),
        }

        for file_name, expected in cases.items():
            with self.subTest(file_name):
                self.assertEqual(beat_info.get_beat_info(file_name), expected)

    def test_missing_info_raises(self):
        with self.assertRaises(ValueError):
            beat_info.get_beat_info("MyBeat.mp3")


class YoutubeTextTest(unittest.TestCase):

    def test_beatname_is_replaced_in_all_parts(self):
        with mock.patch.multiple(
            beat_info,
            BEFORE_TIMESTAMPS="\nBEATNAME before\n",
            AFTER_TIMESTAMPS="\nafter BEATNAME\n",
        ):
            text = beat_info.build_youtube_text("0:00 BEATNAME\n", "Dark Trap")

        self.assertEqual(
            text, "Dark Trap before\n\n0:00 Dark Trap\n\nafter Dark Trap\n"
        )

    def test_empty_parts_are_skipped(self):
        with mock.patch.multiple(
            beat_info, BEFORE_TIMESTAMPS="", AFTER_TIMESTAMPS=" \n"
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
