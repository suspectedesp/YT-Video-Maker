import unittest
from unittest import mock

try:
    import numpy as np
except ImportError:
    np = None

from core import audio_sync, config


@mock.patch.object(config, "SYNC_ASSUME_RECORDING_STARTS", "bars")
@mock.patch.multiple(audio_sync, SYNC_MAX_VARIANTS=3)
class ChooseCutsTest(unittest.TestCase):

    def test_recording_starts_at_the_bars(self):
        self.assertEqual(
            audio_sync.choose_cuts([0, 8, 16], 16, 32, 40),
            ([(16, 0.0), (8, 8), (0, 16)], None),
        )

    def test_recording_starts_with_the_beat(self):
        with mock.patch.object(config, "SYNC_ASSUME_RECORDING_STARTS", "beat"):
            cuts, problem = audio_sync.choose_cuts([16, 0, 8], 16, 32, 40)

        self.assertEqual(cuts, [(0, 16), (8, 8), (16, 0.0)])
        self.assertIsNone(problem)

    def test_recording_does_not_cover_the_bars(self):
        cuts, problem = audio_sync.choose_cuts([100], 16, 32, 40)

        self.assertEqual(cuts, [])
        self.assertIn("does not cover the selected bars", problem)


@unittest.skipIf(np is None, "needs numpy")
class CrossCorrelateTest(unittest.TestCase):

    def setUp(self):
        self.rate = audio_sync.SYNC_SAMPLE_RATE
        self.beat = np.random.default_rng(1).normal(size=20 * self.rate)

    def silence(self, seconds):
        return np.zeros(int(seconds * self.rate))

    def best(self, reference, query):
        position, value = audio_sync.cross_correlate(np, reference, query)[0]

        return position / self.rate, value

    def test_recording_inside_the_beat(self):
        clip = self.beat[5 * self.rate:12 * self.rate]
        seconds, value = self.best(self.beat, clip)

        self.assertEqual(seconds, 5)
        self.assertAlmostEqual(value, 1)

    def test_silence_before_the_beat(self):
        clip = np.concatenate((self.silence(3), self.beat[:7 * self.rate]))
        seconds, value = self.best(self.beat, clip)

        self.assertEqual(seconds, -3)
        self.assertAlmostEqual(value, 1)

    def test_recording_runs_past_the_end(self):
        clip = np.concatenate((self.beat[14 * self.rate:], self.silence(4)))
        seconds, value = self.best(self.beat, clip)

        self.assertEqual(seconds, 14)
        self.assertAlmostEqual(value, 1)

    def test_true_position_of_a_repeating_beat_is_found(self):
        beat = np.tile(self.beat[:4 * self.rate], 8)
        clip = beat[12 * self.rate:22 * self.rate]
        peaks = audio_sync.cross_correlate(np, beat, clip)

        self.assertIn(12 * self.rate, [position for position, _ in peaks])

    def test_other_audio_does_not_match(self):
        other = np.random.default_rng(2).normal(size=10 * self.rate)

        self.assertLess(
            self.best(self.beat, other)[1], audio_sync.SYNC_MIN_CONFIDENCE
        )


if __name__ == "__main__":
    unittest.main()
