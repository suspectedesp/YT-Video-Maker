import contextlib
import io
import os
import shutil
import tempfile
import unittest

from core import ffmpeg_tools
from core.ffmpeg_tools import RenderCancelled, RunControl, parse_progress


class ParseProgressTest(unittest.TestCase):

    def test_values(self):
        for line, expected in (
            ("out_time_us=30000000\n", 0.5),
            ("out_time_us=90000000\n", 1.0),
            ("out_time_us=-5\n", 0.0),
            ("out_time_us=N/A\n", None),
            ("progress=continue\n", None),
        ):
            with self.subTest(line):
                self.assertEqual(parse_progress(line, 60.0), expected)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
class RunControlTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = os.path.join(folder.name, "out.wav")

    def run_sine(self, seconds, control):
        source = f"sine=duration={seconds}"
        with contextlib.redirect_stdout(io.StringIO()):
            ffmpeg_tools.run_command(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", source, self.output],
                duration=seconds, control=control,
            )

    def test_progress_ends_at_one(self):
        seen = []
        self.run_sine(5, RunControl(on_progress=seen.append))
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(seen, sorted(seen))

    def test_cancel_removes_the_unfinished_file(self):
        control = RunControl()
        control.on_progress = lambda fraction: control.cancelled.set()
        with self.assertRaises(RenderCancelled):
            self.run_sine(100000, control)
        self.assertFalse(os.path.exists(self.output))

    def test_earlier_file_survives(self):
        def cancel(control):
            control.on_progress = lambda fraction: control.cancelled.set()
            self.run_sine(100000, control)

        def fail(control):
            with contextlib.redirect_stdout(io.StringIO()):
                ffmpeg_tools.run_command(
                    ["ffmpeg", "-y", "-i", "missing.wav", self.output],
                    duration=1, control=control,
                )

        for run, error in ((cancel, RenderCancelled), (fail, RuntimeError)):
            with self.subTest(run.__name__):
                with open(self.output, "w") as file:
                    file.write("earlier")

                with self.assertRaises(error):
                    run(RunControl())

                with open(self.output) as file:
                    self.assertEqual(file.read(), "earlier")

                self.assertEqual(
                    os.listdir(os.path.dirname(self.output)), ["out.wav"]
                )

    def test_error_contains_the_reason(self):
        with self.assertRaisesRegex(RuntimeError, "No such file"), \
                contextlib.redirect_stdout(io.StringIO()):
            ffmpeg_tools.run_command(
                ["ffmpeg", "-y", "-i", "missing.wav", self.output],
                duration=1, control=RunControl(),
            )


if __name__ == "__main__":
    unittest.main()
