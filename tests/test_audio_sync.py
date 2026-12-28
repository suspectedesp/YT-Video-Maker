import unittest
from unittest import mock

from core import audio_sync


@mock.patch.multiple(
    audio_sync, SYNC_ASSUME_RECORDING_STARTS="bars", SYNC_MAX_VARIANTS=3
)
class ChooseCutsTest(unittest.TestCase):

    def test_recording_starts_at_the_bars(self):
        self.assertEqual(
            audio_sync.choose_cuts([0, 8, 16], 16, 32, 40),
            ([(16, 0.0), (8, 8), (0, 16)], None),
        )

    def test_recording_starts_with_the_beat(self):
        with mock.patch.object(audio_sync, "SYNC_ASSUME_RECORDING_STARTS", "beat"):
            cuts, problem = audio_sync.choose_cuts([16, 0, 8], 16, 32, 40)

        self.assertEqual(cuts, [(0, 16), (8, 8), (16, 0.0)])
        self.assertIsNone(problem)

    def test_recording_does_not_cover_the_bars(self):
        cuts, problem = audio_sync.choose_cuts([100], 16, 32, 40)

        self.assertEqual(cuts, [])
        self.assertIn("does not cover the selected bars", problem)


if __name__ == "__main__":
    unittest.main()
