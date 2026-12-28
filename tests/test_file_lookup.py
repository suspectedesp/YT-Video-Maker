import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from core import beat_info, ffmpeg_tools


class FolderTest(unittest.TestCase):
    """Creates a project folder, its core/ folder and a beat folder."""

    module = None

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = os.path.join(temp.name, "project")
        self.core = os.path.join(self.root, "core")
        self.beats = os.path.join(temp.name, "beats")

        os.makedirs(self.core)
        os.makedirs(self.beats)

        patcher = mock.patch.multiple(
            self.module, BASE_FOLDER=self.root, CORE_FOLDER=self.core
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def create(self, folder, *names):
        paths = [os.path.join(folder, name) for name in names]

        for path in paths:
            with open(path, "w"):
                pass

        return tuple(paths)


class FindFfmpegTest(FolderTest):

    module = ffmpeg_tools

    def find(self, platform="win32", in_path=()):
        def which(name):
            return f"/path/{name}" if name in in_path else None

        with mock.patch("sys.platform", platform), \
                mock.patch("shutil.which", which):
            return ffmpeg_tools.find_ffmpeg()

    def test_order_is_root_core_path(self):
        in_path = ("ffmpeg", "ffprobe")

        self.assertEqual(
            self.find(in_path=in_path), ("/path/ffmpeg", "/path/ffprobe")
        )

        expected = self.create(self.core, "ffmpeg.exe", "ffprobe.exe")
        self.assertEqual(self.find(in_path=in_path), expected)

        expected = self.create(self.root, "ffmpeg.exe", "ffprobe.exe")
        self.assertEqual(self.find(in_path=in_path), expected)

    def test_names_without_exe_outside_windows(self):
        self.create(self.root, "ffmpeg.exe", "ffprobe.exe")
        expected = self.create(self.core, "ffmpeg", "ffprobe")

        self.assertEqual(self.find(platform="linux"), expected)

    def test_both_programs_are_needed(self):
        self.create(self.root, "ffmpeg.exe")

        self.assertEqual(self.find(in_path=("ffmpeg",)), (None, None))


class FindShortsFileTest(FolderTest):

    module = beat_info

    def find(self, selected=""):
        with mock.patch(
            "tkinter.filedialog.askopenfilename", return_value=selected
        ) as dialog, contextlib.redirect_stdout(io.StringIO()):
            try:
                return beat_info.find_shorts_file(self.beats)
            finally:
                self.dialog_shown = dialog.called

    def test_order_is_root_core_beat_folder(self):
        for folder in (self.beats, self.core, self.root):
            expected, = self.create(folder, "shorts.txt")

            self.assertEqual(self.find(), expected)
            self.assertFalse(self.dialog_shown)

    def test_dialog_is_the_last_resort(self):
        expected, = self.create(self.beats, "other.txt")

        self.assertEqual(self.find(selected=expected), expected)
        self.assertTrue(self.dialog_shown)

    def test_cancelled_dialog(self):
        with self.assertRaises(FileNotFoundError):
            self.find()


if __name__ == "__main__":
    unittest.main()
