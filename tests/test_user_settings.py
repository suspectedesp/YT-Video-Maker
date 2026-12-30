import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from core import bar_range, config, user_settings

DEFAULTS = {
    "BEFORE_TIMESTAMPS": "", "AFTER_TIMESTAMPS": "",
    "LEAD_IN_BARS": 1, "LEAD_OUT_BARS": 0,
    "SYNC_ASSUME_RECORDING_STARTS": "bars",
    "ALWAYS_CREATE_FULL_SHORT": False, "THUMBNAIL_MODE": "fit",
}


class UserSettingsTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "user_settings.json")

        for patcher in (
            mock.patch.multiple(config, **DEFAULTS),
            mock.patch.object(user_settings, "DEFAULTS", DEFAULTS),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as file:
            file.write(text)

    def load(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return user_settings.load(self.path)

    def test_every_setting_exists_with_a_valid_default(self):
        for name, is_valid in user_settings.CHECKS.items():
            with self.subTest(name):
                self.assertTrue(is_valid(getattr(config, name)))

    def test_saved_values_are_loaded(self):
        values = dict(DEFAULTS, BEFORE_TIMESTAMPS="F\u00fcr\nBEATNAME",
                      LEAD_IN_BARS=0.5, THUMBNAIL_MODE="fill")
        user_settings.save(self.path, values)

        self.assertEqual(self.load(), {
            "BEFORE_TIMESTAMPS": "F\u00fcr\nBEATNAME", "LEAD_IN_BARS": 0.5,
            "THUMBNAIL_MODE": "fill",
        })

    def test_only_changes_are_saved(self):
        user_settings.save(self.path, dict(DEFAULTS, LEAD_OUT_BARS=2))

        with open(self.path, encoding="utf-8") as file:
            self.assertEqual(json.load(file), {"LEAD_OUT_BARS": 2})

    def test_missing_or_broken_file(self):
        self.assertEqual(self.load(), {})

        for text in ("", "{", "[1]", "null"):
            with self.subTest(text):
                self.write(text)
                self.assertEqual(self.load(), {})

    def test_invalid_values_are_ignored_one_by_one(self):
        self.write(json.dumps({
            "BEFORE_TIMESTAMPS": 5, "LEAD_IN_BARS": -1, "LEAD_OUT_BARS": True,
            "SYNC_ASSUME_RECORDING_STARTS": "end", "THUMBNAIL_MODE": ["fit"],
            "ALWAYS_CREATE_FULL_SHORT": 1, "CRF": 1,
            "AFTER_TIMESTAMPS": "kept",
        }))

        self.assertEqual(self.load(), {"AFTER_TIMESTAMPS": "kept"})

    def test_changes_reach_the_bars(self):
        user_settings.apply({"LEAD_IN_BARS": 3})
        self.assertEqual(bar_range.read_bars("9", "17", 120, 60)["start_bar"], 6)

        # Values that are not given go back to the default
        user_settings.apply({})
        self.assertEqual(bar_range.read_bars("9", "17", 120, 60)["start_bar"], 8)


if __name__ == "__main__":
    unittest.main()
