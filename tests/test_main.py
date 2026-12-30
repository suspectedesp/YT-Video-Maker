import contextlib
import io
import sys
import unittest
from unittest import mock

import main


class MissingFfmpegTest(unittest.TestCase):

    def test_root_window_is_hidden_before_the_error(self):
        # Otherwise tkinter opens an empty window for the message box
        events = mock.MagicMock()

        with mock.patch("tkinter.Tk", events.Tk), \
                mock.patch("tkinter.messagebox.showerror", events.showerror), \
                mock.patch.object(main, "find_ffmpeg", return_value=(None, None)), \
                contextlib.redirect_stdout(io.StringIO()):
            main.main()

        self.assertEqual(
            [call[0] for call in events.mock_calls],
            ["Tk", "Tk().withdraw", "showerror"],
        )


class MissingPackageTest(unittest.TestCase):

    def test_message_explains_the_setup(self):
        # Other tests may have imported the window already
        modules = {
            name: module for name, module in sys.modules.items()
            if name not in ("core.app_window", "core.crop_view", "core.theme",
                            "core.progress_view", "core.result_view")
        }
        modules["customtkinter"] = None

        with mock.patch.dict(sys.modules, modules, clear=True), \
                mock.patch("tkinter.Tk"), \
                mock.patch("tkinter.messagebox.showerror") as showerror, \
                mock.patch.object(main, "find_ffmpeg", return_value=("a", "b")), \
                contextlib.redirect_stdout(io.StringIO()):
            main.main()

        text = showerror.call_args[0][1]
        self.assertIn("setup.bat", text)
        self.assertIn("setup.sh", text)


class CrashTest(unittest.TestCase):

    def start(self, error, log_file):
        with mock.patch.object(main, "main", side_effect=error), \
                mock.patch.object(main, "start_log", return_value=log_file), \
                mock.patch.object(main, "show_startup_error") as show_error, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            exit_code = main.start()

        return exit_code, show_error, errors.getvalue()

    def test_crash_shows_a_message_with_the_log_file(self):
        exit_code, show_error, errors = self.start(ValueError("broken"), "x/log.txt")

        self.assertEqual(exit_code, 1)
        self.assertIn("broken", show_error.call_args[0][1])
        self.assertIn("x/log.txt", show_error.call_args[0][1])
        self.assertIn("Traceback", errors)

    def test_ctrl_c_is_not_a_crash(self):
        exit_code, show_error, _ = self.start(KeyboardInterrupt(), None)

        self.assertEqual(exit_code, 0)
        show_error.assert_not_called()


if __name__ == "__main__":
    unittest.main()
