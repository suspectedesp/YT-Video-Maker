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


if __name__ == "__main__":
    unittest.main()
