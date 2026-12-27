import contextlib
import io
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


if __name__ == "__main__":
    unittest.main()
