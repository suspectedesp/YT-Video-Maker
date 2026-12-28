import unittest

try:
    from core import beat_analysis
except ImportError:
    beat_analysis = None


@unittest.skipIf(beat_analysis is None, "numpy is not installed")
class BeatAnalysisTest(unittest.TestCase):

    def test_parse_key_label(self):
        cases = {
            "Fmin": (5, "min"),
            "Bbm": (10, "min"),
            "Cb": (11, "maj"),
            "F#maj": (6, "maj"),
            "A minor": (9, "min"),
            "H": None,
            "": None,
        }

        for label, expected in cases.items():
            with self.subTest(label):
                self.assertEqual(beat_analysis.parse_key_label(label), expected)

    def test_compare_bpm(self):
        cases = {
            (140, 140): "exact",
            (143, 140): "close",
            (174, 87): "double",
            (70, 140): "half",
            (100, 140): "wrong",
        }

        for (estimate, truth), expected in cases.items():
            with self.subTest(estimate=estimate, truth=truth):
                self.assertEqual(
                    beat_analysis.compare_bpm(estimate, truth), expected
                )


if __name__ == "__main__":
    unittest.main()
