import contextlib
import io
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from core import config, render_job, synced_short
from core.ffmpeg_tools import RenderCancelled, RunControl
from core.render_job import Inputs, RenderError, plan_steps
from core.synced_short import SyncResult

SETTINGS = {
    "chorus_bar": 9, "start_bar": 8, "chorus_end_bar": 17, "end_bar": 17,
    "start_time": 14.0, "end_time": 32.0, "crop_position": 0.0,
}

MEDIA_FUNCTIONS = (
    "create_thumbnail", "create_normal_video", "create_short_mp3",
    "create_short_from_mkv",
)


class RenderJobTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

        self.media = mock.Mock()
        self.media.create_youtube_file.return_value = ("YOUTUBE.txt", [])
        self.media.get_media_duration.return_value = 60.0
        self.steps = []

        names = MEDIA_FUNCTIONS + ("create_youtube_file", "get_media_duration")

        for patcher in (
            mock.patch.multiple(
                render_job, **{name: getattr(self.media, name) for name in names}
            ),
            mock.patch.object(config, "ALWAYS_CREATE_FULL_SHORT", False),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def render(self, mkv_file="take.mkv", control=None):
        inputs = Inputs(
            os.path.join(self.folder, "beat.mp3"), "Beat", 120, "cover.png",
            mkv_file, "shorts.txt", SETTINGS,
        )

        with contextlib.redirect_stdout(io.StringIO()):
            return render_job.render(
                "ffmpeg", "ffprobe", inputs,
                lambda *step: self.steps.append(step), control,
            )

    def render_with_sync(self, sync):
        with mock.patch.object(render_job, "try_synced_short", return_value=sync):
            return self.render()

    def test_steps_without_recording(self):
        expected = ["description", "thumbnail", "video", "short_audio"]
        self.assertEqual(plan_steps(False), expected)

        self.render(mkv_file="")
        self.assertEqual(self.steps[:5], [
            ("description", "running", ""), ("description", "done", ""),
            ("thumbnail", "running", ""), ("video", "running", ""),
            ("short_audio", "running", ""),
        ])
        # These run at the same time, so they can end in any order
        self.assertCountEqual(
            self.steps[5:], [(step, "done", "") for step in expected[1:]]
        )

    def test_old_shorts_are_reported_but_kept(self):
        output = os.path.join(self.folder, "Beat")
        os.mkdir(output)
        old = os.path.join(output, "Beat_SHORT_VIDEO_SYNCED_ALT1.mp4")
        open(old, "w").close()

        self.assertEqual(self.render(mkv_file="").old_files, [old])
        self.assertTrue(os.path.exists(old))

    def test_failed_step_has_the_old_title(self):
        self.media.create_thumbnail.side_effect = RuntimeError("boom")

        with self.assertRaises(RenderError) as caught:
            self.render()

        self.assertEqual(caught.exception.title, "Thumbnail Error")
        self.assertEqual(caught.exception.message, "boom")
        self.media.create_short_from_mkv.assert_not_called()

    def test_independent_steps_run_at_the_same_time(self):
        # Every step waits until all three have started
        barrier = threading.Barrier(3, timeout=2)

        for name in ("create_thumbnail", "create_normal_video",
                     "create_short_mp3"):
            getattr(self.media, name).side_effect = (
                lambda *args: barrier.wait() and None
            )

        self.render(mkv_file="")

    def run_until_stopped(self, *args):
        """Stands for a long encode, the control is the last argument."""
        deadline = time.monotonic() + 2

        while time.monotonic() < deadline:
            args[-1].check()
            time.sleep(0.005)

        raise AssertionError("was not stopped")

    def test_failed_step_stops_the_others(self):
        control = RunControl()
        self.media.create_thumbnail.side_effect = RuntimeError("boom")
        self.media.create_normal_video.side_effect = self.run_until_stopped

        with self.assertRaises(RenderError) as caught:
            self.render(control=control)

        self.assertEqual(caught.exception.title, "Thumbnail Error")
        self.assertFalse(control.cancelled.is_set())  # not by the user

        # The window marks the step that is still running as failed
        last = {step: state for step, state, _ in self.steps}
        self.assertEqual(
            [step for step, state in last.items() if state == "running"],
            ["thumbnail"],
        )
        self.assertEqual(last["video"], "skipped")

    def test_second_failure_is_shown_at_its_own_step(self):
        barrier = threading.Barrier(2, timeout=2)

        def fail(*args):
            barrier.wait()
            raise RuntimeError("disk full")

        self.media.create_normal_video.side_effect = fail
        self.media.create_short_mp3.side_effect = fail

        with self.assertRaises(RenderError) as caught:
            self.render()

        last = {step: (state, detail) for step, state, detail in self.steps}
        both = {"Normal Video Error": "video", "Short MP3 Error": "short_audio"}
        raised = both.pop(caught.exception.title)

        self.assertEqual(last[raised], ("running", ""))
        self.assertEqual(last[both.popitem()[1]], ("failed", "disk full"))

    def test_user_can_cancel_the_parallel_steps(self):
        control = RunControl()

        def cancel(*args):
            control.cancelled.set()

        self.media.create_thumbnail.side_effect = cancel
        self.media.create_normal_video.side_effect = self.run_until_stopped
        self.media.create_short_mp3.side_effect = self.run_until_stopped

        with self.assertRaises(RenderCancelled):
            self.render(control=control)

        self.media.create_short_from_mkv.assert_not_called()

    def test_only_the_video_moves_the_progress_bar(self):
        seen = []
        self.media.create_normal_video.side_effect = (
            lambda *args: args[-1].on_progress(0.25)
        )
        self.media.create_short_mp3.side_effect = (
            lambda *args: args[-1].on_progress(0.75)
        )

        self.render(mkv_file="", control=RunControl(on_progress=seen.append))

        self.assertEqual(seen, [0.25])

    def test_output_folder_cannot_be_created(self):
        with open(os.path.join(self.folder, "Beat"), "w"):
            pass  # a file with the name of the output folder

        with self.assertRaises(RenderError) as caught:
            self.render()

        self.assertEqual(caught.exception.title, "Output Folder Error")

    def test_synced_short_replaces_the_plain_one(self):
        result = self.render_with_sync(SyncResult([("synced.mp4", 0.0, 0.0)]))

        self.assertEqual(self.steps[-1][:2], ("short_video", "skipped"))
        self.assertIsNone(result.short_video)
        self.media.create_short_from_mkv.assert_not_called()

    def test_failed_alignment_falls_back(self):
        result = self.render_with_sync(SyncResult(problem="silent"))

        self.assertIn(("align", "skipped", "silent"), self.steps)
        self.media.create_short_from_mkv.assert_called_once()
        self.assertIsNotNone(result.short_video)

    def test_cancel_during_alignment_stops_everything(self):
        with mock.patch.object(
            synced_short, "find_alignment", side_effect=RenderCancelled
        ), self.assertRaises(RenderCancelled):
            self.render()

        self.media.create_short_from_mkv.assert_not_called()

    def test_cancel_is_noticed_after_the_audio_analysis(self):
        # The analysis itself cannot be interrupted
        control = RunControl()

        def find_alignment(*args):
            control.cancelled.set()
            return [], "nothing found"

        with mock.patch.object(synced_short, "find_alignment", find_alignment), \
                self.assertRaises(RenderCancelled):
            self.render(control=control)

    def test_cancelled_encode_is_not_an_error(self):
        self.media.create_normal_video.side_effect = RenderCancelled

        with self.assertRaises(RenderCancelled):
            self.render()

    def test_unknown_length_does_not_stop_the_video(self):
        self.media.get_media_duration.side_effect = RuntimeError("unreadable")
        self.render(mkv_file="", control=RunControl())

        self.assertIsNone(self.media.create_normal_video.call_args[0][4])


if __name__ == "__main__":
    unittest.main()
