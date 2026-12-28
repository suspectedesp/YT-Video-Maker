import os
import subprocess
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ImportTest(unittest.TestCase):

    def test_main_starts_without_numpy(self):
        # None in sys.modules makes "import numpy" raise ImportError
        code = "import sys; sys.modules['numpy'] = None; import main"

        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=PROJECT_ROOT, capture_output=True, text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
