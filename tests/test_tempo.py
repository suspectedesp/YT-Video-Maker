import importlib.util
import unittest

HAS_NUMPY = importlib.util.find_spec("numpy") is not None

if HAS_NUMPY:
    from beat_synth import SR, make_beat

    from core import beat_analysis


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class TempoTest(unittest.TestCase):

    def test_drum_beats(self):
        cases = [
            (87, "boombap"), (95, "boombap"), (124, "house"), (130, "trap"),
            (140, "trap"), (150, "trap"), (160, "trap"), (174, "house"),
        ]
        settings = beat_analysis.DEFAULTS

        for bpm, style in cases:
            with self.subTest(bpm=bpm, style=style):
                grid, scores = beat_analysis.tempo_curve(
                    make_beat(bpm, style), SR,
                    settings["bpm_min"], settings["bpm_max"],
                )
                result = beat_analysis.choose_tempo(
                    grid, scores,
                    settings["prior_center"], settings["prior_width"],
                )

                self.assertEqual(
                    beat_analysis.compare_bpm(result["bpm"], bpm), "exact",
                    result["bpm_candidates"],
                )


if __name__ == "__main__":
    unittest.main()
