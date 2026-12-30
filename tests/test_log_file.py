import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

from core.log_file import start_log


class StartLogTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = os.path.join(folder.name, "logs")

    def test_console_is_kept(self):
        before = sys.stdout, sys.stderr

        self.assertIsNone(start_log(self.folder))

        self.assertEqual((sys.stdout, sys.stderr), before)
        self.assertFalse(os.path.exists(self.folder))

    def test_without_console_everything_goes_to_the_file_of_the_day(self):
        for text in ("first", "zweiter Stärt \u2713"):
            with mock.patch.object(sys, "stdout", None), \
                    mock.patch.object(sys, "stderr", None):
                path = start_log(
                    self.folder, datetime.datetime(2026, 1, 2, 3, 4, 5)
                )
                print(text)
                print("error " + text, file=sys.stderr)
                sys.stdout.close()

        self.assertEqual(os.path.basename(path), "log_2026-01-02.txt")

        with open(path, encoding="utf-8") as file:
            content = file.read()

        # The second start must not delete the output of the first one
        for text in ("first", "error first", "zweiter Stärt \u2713", "03:04:05"):
            self.assertIn(text, content)

    def test_folder_that_cannot_be_created_does_not_stop_the_program(self):
        with open(self.folder, "w"):
            pass  # a file with this name is in the way

        with mock.patch.object(sys, "stdout", None), \
                mock.patch.object(sys, "stderr", None):
            self.assertIsNone(start_log(self.folder))
            print("no crash")


if __name__ == "__main__":
    unittest.main()
