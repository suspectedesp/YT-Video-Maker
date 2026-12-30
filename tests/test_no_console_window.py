import ast
import glob
import os
import unittest

from core.config import CORE_FOLDER


class NoConsoleWindowTest(unittest.TestCase):

    def test_captured_commands_open_no_console_window(self):
        # Without a console, Windows would open a new one for each of them
        checked = 0

        for path in glob.glob(os.path.join(CORE_FOLDER, "*.py")):
            with open(path, encoding="utf-8") as file:
                tree = ast.parse(file.read())

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue

                names = [keyword.arg for keyword in node.keywords]

                if "capture_output" in names:
                    checked += 1
                    self.assertIn(
                        "creationflags", names, f"{path}, line {node.lineno}"
                    )

        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
