import unittest
from unittest import mock

from core import time_utils


@mock.patch.multiple(time_utils, BEATS_PER_BAR=4, BAR_OFFSET_SECONDS=0.0)
class BarConversionTest(unittest.TestCase):

    def test_bar_to_seconds(self):
        self.assertEqual(time_utils.bar_to_seconds(9, 120), 16.0)

    def test_seconds_to_bar_reverses_it(self):
        for bar in (1, 9, 9.5, 17):
            with self.subTest(bar):
                seconds = time_utils.bar_to_seconds(bar, 140)
                self.assertAlmostEqual(time_utils.seconds_to_bar(seconds, 140), bar)

    def test_bar_offset(self):
        with mock.patch.object(time_utils, "BAR_OFFSET_SECONDS", 1.5):
            self.assertEqual(time_utils.bar_to_seconds(1, 120), 1.5)
            self.assertEqual(time_utils.seconds_to_bar(1.5, 120), 1)


class FormatTest(unittest.TestCase):

    def test_format_time(self):
        self.assertEqual(time_utils.format_time(62.5), "1:02.50")

    def test_format_duration(self):
        self.assertEqual(time_utils.format_duration(12.34), "12.3 s")
        self.assertEqual(time_utils.format_duration(125.3), "2:05.3")


if __name__ == "__main__":
    unittest.main()
