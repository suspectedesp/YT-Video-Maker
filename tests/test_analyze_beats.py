import importlib.util
import os
import subprocess
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipIf(importlib.util.find_spec("numpy") is None, "numpy is not installed")
class AnalyzeBeatsScriptTest(unittest.TestCase):

    def test_help(self):
        result = subprocess.run(
            [sys.executable, "analyze_beats.py", "--help"],
            cwd=PROJECT_ROOT, capture_output=True, text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--calibrate", result.stdout)


if __name__ == "__main__":
    unittest.main()
