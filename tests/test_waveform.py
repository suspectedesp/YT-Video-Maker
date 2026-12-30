import unittest
from unittest import mock

import numpy as np

from core import time_utils
from core.waveform import compute_peaks, drag_range, label_step, last_drag_bar


class PeaksTest(unittest.TestCase):

    def test_loudest_value_per_bucket(self):
        samples = np.array([0, 0.25, -0.5, 0.1])
        self.assertEqual(compute_peaks(samples, 2), [0.5, 1.0])

    def test_silence_and_empty_audio(self):
        self.assertEqual(compute_peaks(np.zeros(4), 2), [0.0, 0.0])
        self.assertEqual(compute_peaks(np.array([]), 2), [])


class DragTest(unittest.TestCase):

    def test_snaps_to_bars(self):
        self.assertEqual(drag_range("start", 8.6, 5, 17, 31), (9, 17))
        self.assertEqual(drag_range("end", 20.3, 9, 17, 31), (9, 20))

    def test_fine_step(self):
        self.assertEqual(drag_range("start", 8.6, 5, 17, 31, 0.25), (8.5, 17))

    def test_edges_cannot_cross_or_leave_the_beat(self):
        self.assertEqual(drag_range("start", 25, 9, 17, 31), (16, 17))
        self.assertEqual(drag_range("start", -3, 9, 17, 31), (1, 17))
        self.assertEqual(drag_range("end", 2, 9, 17, 31), (9, 10))
        self.assertEqual(drag_range("end", 99, 9, 17, 31), (9, 31))

    def test_moving_keeps_the_length(self):
        self.assertEqual(drag_range("move", 12.2, 9, 17, 31), (12, 20))
        self.assertEqual(drag_range("move", 30, 9, 17, 31), (23, 31))

    def test_last_bar_uses_the_same_tolerance_as_the_fields(self):
        with mock.patch.multiple(time_utils, BEATS_PER_BAR=4, BAR_OFFSET_SECONDS=0.0):
            self.assertEqual(last_drag_bar(59.98, 120), 31)

    def test_labels_do_not_overlap(self):
        self.assertEqual([label_step(px) for px in (50, 12, 3)], [1, 4, 16])

    def test_no_room_to_drag(self):
        # The end may lie slightly past the last full bar
        self.assertEqual(drag_range("move", 5, 1, 31.1, 31), (1, 31.1))


if __name__ == "__main__":
    unittest.main()
