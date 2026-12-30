import tkinter as tk
import unittest
from unittest import mock

from core.beat_loader import BeatData

try:
    from core import app_window
except ImportError as error:
    raise unittest.SkipTest(f"needs customtkinter ({error})")


def make_beat(**changes):
    values = dict(
        audio_file="beats/Dark Trap 120 Fmin.mp3", name="Dark Trap",
        known=(120, "Fmin"), suggestion=None, note=None, duration=60.0,
        images=["beats/cover.png", "beats/other.png"],
        videos=["beats/take1.mkv"], shorts_file="beats/shorts.txt",
    )
    values.update(changes)

    return BeatData(**values)


class FitWindowTest(unittest.TestCase):

    def test_sizes(self):
        for screen, expected in (
            ((1920, 1080, 1.0), (1080, 780)),
            ((1366, 768, 1.0), (1080, 688)),
            ((1920, 1080, 1.5), (1080, 640)),
            ((1366, 768, 1.5), (910, 432)),
        ):
            with self.subTest(screen):
                self.assertEqual(app_window.fit_window(*screen), expected)


class AppWindowTest(unittest.TestCase):

    def setUp(self):
        patchers = (
            mock.patch.object(
                app_window, "load_preview",
                return_value=app_window.Preview("info", (1920, 1080), "", "none"),
            ),
            mock.patch.multiple(
                "core.bar_range", LEAD_IN_BARS=1, LEAD_OUT_BARS=0
            ),
            mock.patch.multiple(
                "core.time_utils", BEATS_PER_BAR=4, BAR_OFFSET_SECONDS=0.0
            ),
        )

        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

        try:
            self.window = app_window.AppWindow("ffmpeg", "ffprobe")
        except tk.TclError as error:
            self.skipTest(f"needs a display ({error})")

        self.addCleanup(self.window.destroy)
        self.window.withdraw()

    def assert_ready(self):
        self.assertIsNone(self.window.problem)
        self.assertEqual(self.window.create_button.cget("state"), "normal")

    def assert_blocked(self, reason):
        self.assertIn(reason, self.window.status.cget("text"))
        self.assertEqual(self.window.create_button.cget("state"), "disabled")

        with self.assertRaisesRegex(ValueError, reason):
            self.window.collect()

    def test_known_values(self):
        beat = make_beat()
        self.window.show_beat(beat)
        self.assert_ready()

        inputs = self.window.collect()
        self.assertEqual(
            (inputs.audio_file, inputs.beat_name, inputs.bpm, inputs.image_file,
             inputs.mkv_file, inputs.shorts_file),
            (beat.audio_file, "Dark Trap", 120, "beats/cover.png",
             "beats/take1.mkv", "beats/shorts.txt"),
        )
        self.assertEqual(
            sorted(inputs.settings),
            ["chorus_bar", "chorus_end_bar", "crop_position", "end_bar",
             "end_time", "start_bar", "start_time"],
        )

    def test_invalid_end_bar(self):
        self.window.show_beat(make_beat())
        self.window.short_card.end_var.set("999")
        self.assert_blocked("after the end of the beat")

        self.window.short_card.end_var.set("9")
        self.assert_ready()

    def test_no_recording(self):
        self.window.show_beat(make_beat(videos=[]))
        self.assert_ready()
        self.assertEqual(self.window.collect().mkv_file, "")

    def test_missing_artwork(self):
        self.window.show_beat(make_beat(images=[]))
        self.assert_blocked("artwork")

    def test_missing_description_template(self):
        self.window.show_beat(make_beat(shorts_file=None))
        self.assert_blocked("shorts.txt")

        with mock.patch.object(
            app_window.filedialog, "askopenfilename", return_value="my.txt"
        ):
            self.window.choose_shorts_file()

        self.assert_ready()
        self.assertEqual(self.window.collect().shorts_file, "my.txt")

    def test_bpm_change_updates_the_bars(self):
        self.window.show_beat(make_beat())
        self.window.beat_card.scale_bpm(2)

        inputs = self.window.collect()
        self.assertEqual(inputs.bpm, 240)
        self.assertEqual(inputs.settings["end_time"], 8.0)

    def test_nothing_detected(self):
        self.window.show_beat(make_beat(known=None, note="no numpy"))
        self.assert_blocked("BPM")

        self.window.beat_card.bpm_var.set("120")
        self.assert_blocked("key")

        self.window.beat_card.key_var.set("Fmin")
        self.assert_ready()

    def test_cancelled_file_dialog_keeps_the_choice(self):
        self.window.show_beat(make_beat())
        card = self.window.artwork_card

        for answer, expected in (
            ("", "beats/cover.png"),
            ("elsewhere/new.png", "elsewhere/new.png"),
        ):
            with mock.patch.object(
                app_window.filedialog, "askopenfilename", return_value=answer
            ):
                card.menu_changed(app_window.CHOOSE_FILE)

            self.assertEqual(self.window.collect().image_file, expected)
            self.assertEqual(card.menu.get(), expected.split("/")[-1])

    def test_no_video_can_be_chosen(self):
        self.window.show_beat(make_beat())
        self.window.recording_card.menu_changed(app_window.NO_VIDEO)
        self.assertEqual(self.window.collect().mkv_file, "")

    def test_same_file_name_in_two_folders(self):
        self.window.show_beat(make_beat())
        card = self.window.artwork_card
        card.add_file("elsewhere/cover.png")
        self.assertEqual(self.window.collect().image_file, "elsewhere/cover.png")

        card.menu_changed("cover.png")
        self.assertEqual(self.window.collect().image_file, "beats/cover.png")

    def test_late_preview_of_another_file_is_ignored(self):
        self.window.show_beat(make_beat())
        card = self.window.recording_card
        self.window.show_beat(make_beat(videos=[]))

        card.show_preview("beats/take1.mkv", app_window.Preview(
            "old info", (1920, 1080), "", "none"
        ))
        self.assertNotIn("old info", card.info.cget("text"))


if __name__ == "__main__":
    unittest.main()
