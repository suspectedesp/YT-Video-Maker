import os
import tempfile
import unittest

from core.window_state import load_size, save_size


class WindowStateTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "window_state.json")

    def test_saved_size_is_loaded(self):
        save_size(self.path, 1200, 800)
        self.assertEqual(load_size(self.path), (1200, 800))

    def test_missing_file(self):
        self.assertIsNone(load_size(self.path))

    def test_broken_files(self):
        for content in (
            b"", b"{", b"[]", b"5", b"\xff\xfe", b'{"width": 900}',
            b'{"width": "900", "height": 700}', b'{"width": 900, "height": 0}',
            b'{"width": 900, "height": NaN}', b'{"width": true, "height": 700}',
        ):
            with self.subTest(content):
                with open(self.path, "wb") as file:
                    file.write(content)

                self.assertIsNone(load_size(self.path))

    def test_write_errors_are_ignored(self):
        save_size(self.folder, 1200, 800)  # a folder, not a file
        save_size(os.path.join(self.folder, "no", "file.json"), 1200, 800)


if __name__ == "__main__":
    unittest.main()
