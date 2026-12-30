import contextlib
import io
import os
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

from core.beat_loader import BeatData
from core.render_job import RenderError

try:
    from core import app_window, shorts_dialog
except ImportError as error:
    raise unittest.SkipTest(f"needs customtkinter ({error})")


def make_beat(**changes):
    values = dict(
        audio_file="beats/Dark Trap 120 Fmin.mp3", name="Dark Trap",
        known=(120, "Fmin"), suggestion=None, note=None, duration=60.0,
        images=["beats/cover.png", "beats/other.png"],
        videos=["beats/take1.mkv"], shorts_file="beats/shorts.txt",
        text_files=[],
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

    def test_saved_size_is_limited_to_the_screen(self):
        for size, expected in (((1400, 900), (1400, 900)),
                               ((3000, 2000), (1920, 1000))):
            self.assertEqual(
                app_window.fit_window(1920, 1080, 1.0, *size), expected
            )


class AppWindowTest(unittest.TestCase):

    def setUp(self):
        patchers = (
            mock.patch.object(
                app_window, "load_preview",
                return_value=app_window.Preview("info", (1920, 1080), "", "none"),
            ),
            mock.patch.object(app_window, "load_size", return_value=None),
            mock.patch.object(app_window, "load_peaks", return_value=[0.5, 1.0]),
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

    def test_long_short_is_only_a_warning(self):
        card = self.window.short_card
        self.window.show_beat(make_beat(duration=400.0))
        self.assertFalse(card.warning.grid_info())

        card.end_var.set("120")
        self.assertTrue(card.warning.grid_info())
        self.assert_ready()

        card.end_var.set("999")
        self.assertFalse(card.warning.grid_info())

    def test_status_colors(self):
        theme = app_window.theme

        for changes, end_bar, color in (
            ({}, "9", theme.SUCCESS),
            ({"images": []}, "9", theme.WARNING),       # something is missing
            ({"shorts_file": None}, "9", theme.WARNING),
            ({}, "999", theme.ERROR),                   # something is wrong
        ):
            with self.subTest(changes=changes, end_bar=end_bar):
                self.window.show_beat(make_beat(**changes))
                self.window.short_card.end_var.set(end_bar)
                self.assertEqual(self.window.status.cget("text_color"), color)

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

        # Next to "Create", so nobody has to scroll to find it
        button = self.window.shorts_button
        self.assertTrue(button.grid_info())
        self.assertIs(button.master, self.window.create_button.master)

        with mock.patch.object(
            app_window.filedialog, "askopenfilename", return_value="my.txt"
        ):
            self.window.choose_shorts_file()

        self.assert_ready()
        self.assertEqual(self.window.collect().shorts_file, "my.txt")
        self.assertFalse(button.grid_info())

    def test_other_text_files_are_offered(self):
        window = self.window
        files = ["beats/info.txt", "beats/template.txt"]

        # Not without a reason
        window.show_beat(make_beat())
        self.assertIsNone(window.shorts_dialog)

        window.show_beat(make_beat(shorts_file=None, text_files=files))
        dialog = window.shorts_dialog
        self.assertEqual(dialog.menu.cget("values"), ["info.txt", "template.txt"])
        self.assertEqual(dialog.menu.get(), "info.txt")

        # Nothing is used before the user has confirmed it
        self.assert_blocked("shorts.txt")

        dialog.menu_changed("template.txt")
        dialog.use()
        self.assertFalse(dialog.winfo_exists())
        self.assert_ready()
        self.assertEqual(window.collect().shorts_file, "beats/template.txt")

    def test_preview_of_a_text_file_in_the_windows_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shorts.txt")

            with open(path, "wb") as file:
                file.write("0:00 F\u00fcr".encode("cp1252"))

            self.assertEqual(shorts_dialog.read_start(path), "0:00 F\u00fcr")

    def test_offered_text_files_can_be_declined(self):
        window = self.window
        beat = make_beat(shorts_file=None, text_files=["beats/info.txt"])

        window.show_beat(beat)
        first = window.shorts_dialog
        first.destroy()  # "Not now"
        self.assert_blocked("shorts.txt")
        self.assertTrue(window.shorts_button.grid_info())

        # The question of an older beat must not stay open
        window.show_beat(beat)
        second = window.shorts_dialog
        window.show_beat(make_beat())
        self.assertFalse(second.winfo_exists())

        window.show_beat(beat)

        with mock.patch.object(
            app_window.filedialog, "askopenfilename", return_value="my.txt"
        ):
            window.shorts_dialog.browse()

        self.assertEqual(window.collect().shorts_file, "my.txt")

    def test_window_closes_with_an_open_popup(self):
        window = app_window.AppWindow("ffmpeg", "ffprobe")
        window.withdraw()
        window.show_beat(
            make_beat(shorts_file=None, text_files=["beats/info.txt"])
        )
        window.update()

        window.destroy()  # used to fail because of the timers of the popup

        with self.assertRaises(tk.TclError):
            window.winfo_exists()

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

    # --- Tabs -------------------------------------------------

    def test_recording_comes_first(self):
        window = self.window
        window.show_beat(make_beat())

        self.assertEqual(window.tab, app_window.RECORDING_TAB)
        self.assertTrue(window.next_button.grid_info())
        self.assertFalse(window.create_button.grid_info())

        with mock.patch.object(window, "start_render") as start_render:
            window.next_or_create()  # Enter
            self.assertEqual(window.tab, app_window.DETAILS_TAB)
            self.assertFalse(window.next_button.grid_info())
            self.assertTrue(window.create_button.grid_info())
            start_render.assert_not_called()

            window.next_or_create()
            start_render.assert_called_once()

        # A new beat starts with its recording again
        window.show_beat(make_beat())
        self.assertEqual(window.tab, app_window.RECORDING_TAB)

    def test_preview_follows_the_window_size(self):
        self.window.show_beat(make_beat())
        card = self.window.recording_card
        card.view.picture.photo = mock.Mock()

        with mock.patch.object(card, "start_preview") as start_preview:
            card.refresh_preview()
            start_preview.assert_not_called()

            card.view.preview_size = lambda: (1234, 567)
            card.refresh_preview()
            start_preview.assert_called_once_with("beats/take1.mkv")

    def test_grabbing_the_crop_frame_does_not_move_it(self):
        view = self.window.recording_card.view
        view.picture.photo = mock.Mock(
            **{"width.return_value": 640, "height.return_value": 360}
        )
        view.picture.photo_origin = lambda: (0, 0)

        with mock.patch.object(view, "draw_crop"):
            view.source_size = (1920, 1080)
            view.set_enabled(True)
            view.set_position(0)

            # The frame reaches from 219 to 421
            view.start_drag(mock.Mock(x=400))
            self.assertEqual(view.position, 0)

            view.drag(mock.Mock(x=400 + 109))
            self.assertAlmostEqual(view.position, 0.5, delta=0.01)

            view.start_drag(mock.Mock(x=640))  # outside: jumps there
            self.assertEqual(view.position, 1)

    # --- Waveform ---------------------------------------------

    def drag(self, from_bar, to_bar, state=0):
        """120 BPM: a bar has 2 s, the 60 s beat ends at bar 31."""
        view = self.window.short_card.waveform
        view.canvas.winfo_width = lambda: 900  # 30 pixels per bar

        for action, bar in ((view.start_drag, from_bar),
                            (view.continue_drag, to_bar),
                            (view.end_drag, to_bar)):
            action(mock.Mock(x=(bar - 1) * 30, state=state))

        card = self.window.short_card

        return card.start_var.get(), card.end_var.get()

    def test_dragging_writes_into_the_fields(self):
        self.window.show_beat(make_beat())
        self.window.short_card.set_bars(9, 17)

        self.assertEqual(self.drag(17, 20.3), ("9", "20"))
        self.assertEqual(self.drag(9, 5.2), ("5", "20"))
        self.assertEqual(self.drag(10, 14), ("9", "24"))
        self.assertEqual(self.drag(9, 8.3, state=1), ("8.25", "24"))
        self.assertEqual(self.drag(2, 5), ("8.25", "24"))  # outside

        self.assertEqual(self.window.collect().settings["chorus_bar"], 8.25)
        self.assert_ready()

    def test_moving_past_the_old_range_is_never_invalid(self):
        self.window.show_beat(make_beat())
        self.window.short_card.set_bars(2, 4)
        reasons = []

        with mock.patch.object(
            self.window, "set_status", lambda text, color: reasons.append(text)
        ):
            self.assertEqual(self.drag(3, 20), ("19", "21"))

        self.assertEqual(set(reasons), {"Ready."})

    def test_invalid_fields_hide_the_selection(self):
        self.window.show_beat(make_beat())
        view = self.window.short_card.waveform

        for variable, text in (
            (self.window.short_card.end_var, "999"),
            (self.window.beat_card.bpm_var, "abc"),
        ):
            old_text = variable.get()
            variable.set(text)
            self.assertIsNone(view.bars)
            self.assertIsNone(view.edge_at(10))

            variable.set(old_text)
            self.assertIsNotNone(view.bars)

    def test_without_numpy(self):
        view = self.window.short_card.waveform

        with mock.patch.object(app_window, "load_peaks", side_effect=ImportError):
            self.window.show_beat(make_beat())
            self.wait_for(lambda: "numpy" in view.message)

        self.assert_ready()
        self.assertIsNotNone(view.bars)

    # --- Rendering --------------------------------------------

    def start(self, render, beat=None):
        """Press "Create" with a fake render function."""
        for patcher in (
            mock.patch.object(app_window, "render", render),
            mock.patch.object(app_window, "open_path"),
            mock.patch.object(app_window.messagebox, "askokcancel"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            patcher.__enter__()
            self.addCleanup(patcher.__exit__, None, None, None)

        self.window.show_beat(beat or make_beat())
        self.window.create()
        self.assertEqual(self.window.page, "render")

    def wait_for(self, condition):
        end = time.time() + 5

        while not condition():
            self.assertLess(time.time(), end, "timeout")
            self.window.runner.drain()
            time.sleep(0.005)

    @staticmethod
    def render_until_cancelled(ffmpeg, ffprobe, inputs, on_step, control):
        on_step("description", "running", "")
        control.on_progress(0.5)
        control.cancelled.wait(5)
        control.check()

    def test_cancel_returns_to_the_same_inputs(self):
        self.start(self.render_until_cancelled)
        self.window.cancel_render()
        self.wait_for(lambda: self.window.page == "main")

        self.assertIn("Cancelled", self.window.status.cget("text"))
        self.assert_ready()
        self.assertEqual(self.window.beat_card.bpm_var.get(), "120")
        self.assertEqual(self.window.collect().image_file, "beats/cover.png")

    def test_failed_step_is_marked(self):
        def render(ffmpeg, ffprobe, inputs, on_step, control):
            on_step("description", "running", "")
            on_step("description", "done", "")
            on_step("thumbnail", "running", "")
            raise RenderError("Thumbnail Error", "boom")

        self.start(render)
        self.wait_for(lambda: self.window.control is None)

        view = self.window.pages["render"]
        self.assertEqual(self.window.page, "render")
        self.assertEqual(view.states["description"], "done")
        self.assertEqual(view.states["thumbnail"], "failed")

        self.window.leave_render_page()
        self.assertEqual(self.window.page, "main")
        self.assert_ready()

    def test_no_other_beat_while_rendering(self):
        self.start(self.render_until_cancelled)

        with mock.patch.object(
            app_window.filedialog, "askopenfilename"
        ) as dialog:
            self.window.choose_beat()

        dialog.assert_not_called()
        self.window.cancel_render()
        self.wait_for(lambda: self.window.page == "main")

    def test_closing_waits_for_the_end_of_the_job(self):
        self.start(self.render_until_cancelled)

        with mock.patch.object(self.window, "finish_closing") as finish:
            app_window.messagebox.askokcancel.return_value = False
            self.window.close()
            self.assertFalse(self.window.control.cancelled.is_set())

            app_window.messagebox.askokcancel.return_value = True
            self.window.close()
            finish.assert_not_called()

            self.wait_for(lambda: finish.called)

        self.assertTrue(self.window.render_finished.is_set())

    def test_interrupt_stops_the_job(self):
        self.start(self.render_until_cancelled)
        self.assertTrue(self.window.stop_render(timeout=5))
        self.wait_for(lambda: self.window.control is None)


if __name__ == "__main__":
    unittest.main()
