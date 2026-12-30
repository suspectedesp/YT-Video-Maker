import unittest

from core.summary import RenderResult, result_files, result_notes
from core.synced_short import SyncResult
from core.time_utils import StepTimer


def make_result(**changes):
    values = dict(
        output_folder="out", normal_video="out/a.mp4", short_mp3="out/a.mp3",
        short_video=None, thumbnail="out/a.jpg", youtube_file="out/YOUTUBE.txt",
        youtube_warnings=[], settings={"start_bar": 1, "end_bar": 9},
        sync=SyncResult(), timer=StepTimer(),
    )
    values.update(changes)

    return RenderResult(**values)


class ResultFilesTest(unittest.TestCase):

    def test_without_recording(self):
        self.assertEqual(
            result_files(make_result()),
            [("Full video", "out/a.mp4"), ("Thumbnail", "out/a.jpg"),
             ("Short audio", "out/a.mp3"), ("Description", "out/YOUTUBE.txt")],
        )
        self.assertEqual(result_notes(make_result()), [])

    def test_two_aligned_shorts(self):
        sync = SyncResult([("s.mp4", 0.0, 0.0), ("s_ALT1.mp4", 8.0, 0.0)], "loop")
        files = result_files(make_result(sync=sync))

        self.assertIn(("Aligned Short", "s.mp4"), files)
        self.assertIn(("Aligned Short (alternative 1)", "s_ALT1.mp4"), files)
        self.assertEqual(len(files), 6)

        (title, text), = result_notes(make_result(sync=sync))
        self.assertEqual(title, "Aligned Short")
        self.assertIn("loop", text)

    def test_alignment_not_possible(self):
        result = make_result(short_video="v.mp4", sync=SyncResult(problem="silent"))

        self.assertIn(("Short without audio", "v.mp4"), result_files(result))

        text = "\n".join(text for _, text in result_notes(result))
        self.assertIn("silent", text)
        self.assertIn("contains NO audio", text)


if __name__ == "__main__":
    unittest.main()
