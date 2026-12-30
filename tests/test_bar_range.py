import unittest
from unittest import mock

from core import bar_range, config, time_utils


class ReadBarsTest(unittest.TestCase):
    """120 BPM in 4/4 = 2 s per bar, so a 60 s beat ends at bar 31."""

    def setUp(self):
        for patcher in (
            mock.patch.multiple(config, LEAD_IN_BARS=1, LEAD_OUT_BARS=0),
            mock.patch.multiple(time_utils, BEATS_PER_BAR=4, BAR_OFFSET_SECONDS=0.0),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def read(self, start, end):
        return bar_range.read_bars(start, end, 120, 60.0)

    def test_lead_in_is_applied(self):
        bars = self.read("9", "17")
        self.assertEqual((bars["start_bar"], bars["end_bar"]), (8, 17))
        self.assertEqual((bars["start_time"], bars["end_time"]), (14.0, 32.0))

    def test_lead_in_stops_at_bar_one(self):
        self.assertEqual(self.read("1", "9")["start_bar"], 1)

    def test_comma_is_accepted(self):
        self.assertEqual(self.read("9,5", "17")["chorus_bar"], 9.5)

    def test_end_slightly_past_the_beat_is_clamped(self):
        self.assertEqual(self.read("9", "31.1")["end_time"], 60.0)

    def test_warning_only_above_the_limit(self):
        with mock.patch.object(bar_range, "SHORTS_MAX_SECONDS", 180):
            for end_time, warns in ((190.0, False), (190.5, True)):
                with self.subTest(end_time):
                    warning = bar_range.length_warning(
                        {"start_time": 10.0, "end_time": end_time}
                    )
                    self.assertEqual(warning is not None, warns)

    def test_invalid_input(self):
        for start, end in (("", "9"), ("x", "9"), ("nan", "9"), ("9", "inf"),
                           ("0", "9"), ("9", "9"), ("40", "41"), ("9", "32")):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.read(start, end)


if __name__ == "__main__":
    unittest.main()
