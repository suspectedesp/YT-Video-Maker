import os
import unittest

from core import config


class ConfigTest(unittest.TestCase):

    def test_base_folder_is_the_project_root(self):
        self.assertTrue(os.path.isfile(os.path.join(config.BASE_FOLDER, "main.py")))

    def test_analysis_settings_can_be_edited(self):
        for name in (
            "BPM_MIN", "BPM_MAX", "PRIOR_CENTER", "PRIOR_WIDTH", "KEY_PROFILE",
            "BASS_WEIGHT", "MINOR_BIAS", "HPSS", "MAX_SECONDS",
        ):
            with self.subTest(name):
                self.assertTrue(hasattr(config, f"ANALYSIS_{name}"))


if __name__ == "__main__":
    unittest.main()
