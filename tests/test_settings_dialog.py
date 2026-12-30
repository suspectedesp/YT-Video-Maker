import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

from core import config, user_settings

try:
    from core import app_window
except ImportError as error:
    raise unittest.SkipTest(f"needs customtkinter ({error})")

DEFAULTS = {
    "BEFORE_TIMESTAMPS": "", "AFTER_TIMESTAMPS": "",
    "LEAD_IN_BARS": 1, "LEAD_OUT_BARS": 0,
    "SYNC_ASSUME_RECORDING_STARTS": "bars",
    "ALWAYS_CREATE_FULL_SHORT": False, "THUMBNAIL_MODE": "fit",
}


class SettingsDialogTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "user_settings.json")

        for patcher in (
            mock.patch.multiple(config, **DEFAULTS),
            mock.patch.object(user_settings, "DEFAULTS", DEFAULTS),
            mock.patch.object(app_window, "USER_SETTINGS_FILE", self.path),
            mock.patch.object(app_window, "load_size", return_value=None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        try:
            self.window = app_window.AppWindow("ffmpeg", "ffprobe")
        except tk.TclError as error:
            self.skipTest(f"needs a display ({error})")

        self.addCleanup(self.window.destroy)
        self.window.withdraw()
        self.dialog = self.window.open_settings()

    def test_save(self):
        dialog = self.dialog
        dialog.before.insert("1.0", "BEATNAME\nFree")
        dialog.lead_in.set("0")
        dialog.lead_out.set("0,5")
        dialog.recording.set("The start of the beat")
        dialog.thumbnail.set("Fill the frame")
        dialog.full_short.select()
        dialog.save()

        self.assertFalse(dialog.winfo_exists())

        expected = {
            "BEFORE_TIMESTAMPS": "BEATNAME\nFree", "AFTER_TIMESTAMPS": "",
            "LEAD_IN_BARS": 0, "LEAD_OUT_BARS": 0.5,
            "SYNC_ASSUME_RECORDING_STARTS": "beat",
            "ALWAYS_CREATE_FULL_SHORT": True, "THUMBNAIL_MODE": "fill",
        }
        self.assertEqual(user_settings.current(), expected)
        self.assertEqual(
            dict(DEFAULTS, **user_settings.load(self.path)), expected
        )

        # The fields of the bars say what the numbers mean
        card = self.window.short_card
        self.assertEqual(card.start_label.cget("text"), "Start bar")
        self.assertEqual(card.end_label.cget("text"), "Chorus end bar")

    def test_available_before_a_beat_is_chosen(self):
        self.dialog.destroy()
        self.assertEqual(self.window.page, "empty")

        with mock.patch.object(app_window, "SettingsDialog") as dialog:
            self.window.empty_settings_button.invoke()

        dialog.assert_called_once()

    def test_current_values_are_shown(self):
        self.dialog.destroy()
        user_settings.apply({"AFTER_TIMESTAMPS": "bye", "THUMBNAIL_MODE": "fill"})

        self.assertEqual(
            self.window.open_settings().read(), user_settings.current()
        )

    def test_cancel_changes_nothing(self):
        self.dialog.lead_in.set("4")
        self.dialog.destroy()

        self.assertEqual(user_settings.current(), DEFAULTS)
        self.assertFalse(os.path.exists(self.path))

    def test_reset_has_to_be_saved(self):
        self.dialog.destroy()
        user_settings.apply({"LEAD_IN_BARS": 4, "BEFORE_TIMESTAMPS": "hi"})

        dialog = self.window.open_settings()
        dialog.reset()
        self.assertEqual(config.LEAD_IN_BARS, 4)

        dialog.save()
        self.assertEqual(user_settings.current(), DEFAULTS)

    def test_invalid_number_keeps_the_popup_open(self):
        for text in ("", "x", "-1", "nan"):
            with self.subTest(text):
                self.dialog.lead_in.set(text)
                self.dialog.save()
                self.assertIn("Lead-in", self.dialog.error.cget("text"))

        self.assertTrue(self.dialog.winfo_exists())
        self.assertEqual(user_settings.current(), DEFAULTS)

    def test_failed_save_keeps_the_popup_open(self):
        self.dialog.lead_in.set("2")

        with mock.patch.object(
            user_settings, "save", side_effect=OSError("disk full")
        ):
            self.dialog.save()

        self.assertIn("disk full", self.dialog.error.cget("text"))
        self.assertTrue(self.dialog.winfo_exists())
        self.assertEqual(user_settings.current(), DEFAULTS)


if __name__ == "__main__":
    unittest.main()
