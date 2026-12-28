import json
import os
import struct
import tempfile
import unittest
from unittest import mock

from core import auto_beat_info
from core.audio_tags import (
    key_from_tags,
    parse_tag_bpm,
    parse_tag_key,
    read_acid_tempo,
    read_audio_tags,
    read_mp4_tempo,
)
from core.ffmpeg_tools import read_media_tags


class TagValueTest(unittest.TestCase):

    def test_key(self):
        cases = {
            "4A": "Fmin", "8A": "Amin", "8B": "Cmaj", "1A": "G#min",
            "04a": "Fmin", "1m": "Amin", "1d": "Cmaj", "Fm": "Fmin",
            "Bbm": "A#min", "F# minor": "F#min",
            "o": None, "13A": None, "0A": None, "13m": None, "": None,
        }

        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_tag_key(text), expected)

    def test_bpm(self):
        cases = {
            "140": 140, "140.00": 140, "87,5": 87.5,
            "0": None, "abc": None, "": None, "nan": None,
            "39": None, "301": None,
        }

        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_tag_bpm(text), expected)

    def test_comment_only_without_key_tag(self):
        self.assertEqual(key_from_tags({"COMMENT": "4A - 7"}), "Fmin")
        self.assertIsNone(key_from_tags({"COMMENT": "mixed in 4A"}))
        self.assertIsNone(key_from_tags({"COMMENT": "4A - 7", "TKEY": "o"}))


class MediaTagsTest(unittest.TestCase):

    def read(self, output):
        with mock.patch("core.ffmpeg_tools.subprocess.run") as run:
            run.return_value.stdout = output
            return read_media_tags("ffprobe", "beat.mp3")

    def test_format_and_stream_tags(self):
        output = json.dumps({
            "streams": [{"tags": {"bpm": "90", "key": "Fm"}}, {}],
            "format": {"tags": {"BPM": "140", "title": "Gr\u00fc\u00dfe"}},
        }, ensure_ascii=False).encode("utf-8")

        self.assertEqual(
            self.read(output),
            {"BPM": "140", "KEY": "Fm", "TITLE": "Gr\u00fc\u00dfe"},
        )

    def test_broken_output(self):
        for output in (b"", b"{broken", b"[]", b"\xff"):
            with self.subTest(output=output):
                self.assertEqual(self.read(output), {})


def atom(name, content):
    return struct.pack(">I4s", 8 + len(content), name) + content


def mp4_file(bpm, wide_mdat=False):
    data = atom(b"data", struct.pack(">II", 21, 0) + struct.pack(">H", bpm))
    ilst = atom(b"ilst", atom(b"\xa9nam", b"x") + atom(b"tmpo", data))
    moov = atom(b"moov", atom(b"udta", atom(b"meta", bytes(4) + ilst)))
    mdat = atom(b"mdat", bytes(50))

    if wide_mdat:
        mdat = struct.pack(">I4sQ", 1, b"mdat", 16 + 50) + bytes(50)

    return atom(b"ftyp", b"M4A ") + mdat + moov


def wav_file(bpm, flags=0):
    acid = struct.pack("<IHHfIHHf", flags, 60, 0, 0, 16, 4, 4, bpm)
    chunks = b"data" + struct.pack("<I", 3) + bytes(4)  # odd size + padding
    chunks += b"acid" + struct.pack("<I", len(acid)) + acid

    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks


class BinaryTempoTest(unittest.TestCase):

    def check(self, reader, content):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "beat")

            with open(path, "wb") as file:
                file.write(content)

            return reader(path)

    def test_mp4(self):
        self.assertEqual(self.check(read_mp4_tempo, mp4_file(140)), 140)
        self.assertEqual(self.check(read_mp4_tempo, mp4_file(87, True)), 87)
        self.assertIsNone(self.check(read_mp4_tempo, mp4_file(0)))

    def test_mp4_last_atom_without_size(self):
        content = mp4_file(140)
        position = content.index(b"moov") - 4
        content = content[:position] + bytes(4) + content[position + 4:]

        self.assertEqual(self.check(read_mp4_tempo, content), 140)

    def test_acid(self):
        self.assertEqual(self.check(read_acid_tempo, wav_file(92.5)), 92.5)
        self.assertIsNone(self.check(read_acid_tempo, wav_file(92.5, flags=1)))

    def test_truncated_or_wrong_files(self):
        for reader, content in (
            (read_mp4_tempo, mp4_file(140)), (read_acid_tempo, wav_file(140)),
        ):
            for size in range(len(content)):
                self.assertIsNone(self.check(reader, content[:size]), size)

            self.assertIsNone(self.check(reader, b"fLaC" + bytes(100)))

        self.assertIsNone(read_mp4_tempo("missing"))
        self.assertIsNone(read_acid_tempo("missing"))

    def test_unusable_binary_tempo(self):
        with mock.patch("core.audio_tags.read_media_tags", return_value={}):
            for bpm in (0, float("nan"), 1000):
                tags = self.check(
                    lambda path: read_audio_tags("ffprobe", path), wav_file(bpm)
                )
                self.assertEqual(tags, {"bpm": None, "key": None})


ESTIMATE = {
    "bpm": 140.0, "bpm_candidates": [140.0, 70.0, 93.35],
    "key": "Fmin", "key_candidates": ["Fmin", "G#maj", "Cmin"],
    "key_confidence": 0.01,
}


class MergeTest(unittest.TestCase):

    def merge(self, bpm, key, estimate=ESTIMATE):
        return auto_beat_info.merge_values({"bpm": bpm, "key": key}, estimate)

    def test_no_tags(self):
        result = self.merge(None, None)

        self.assertEqual((result["bpm"], result["key"]), (140.0, "Fmin"))
        self.assertEqual(result["bpm_source"], auto_beat_info.FROM_AUDIO)
        self.assertTrue(result["key_uncertain"])

    def test_only_bpm_tag(self):
        result = self.merge(70.0, None)

        self.assertEqual(result["bpm_candidates"], [70.0, 140.0, 93.35])
        self.assertEqual(result["bpm_source"], auto_beat_info.FROM_TAGS)
        self.assertEqual(result["key_source"], auto_beat_info.FROM_AUDIO)
        self.assertIsNone(result["bpm_conflict"])

    def test_only_key_tag(self):
        result = self.merge(None, "Cmin")

        self.assertEqual(result["key_candidates"], ["Cmin", "Fmin", "G#maj"])
        self.assertFalse(result["key_uncertain"])

    def test_conflict(self):
        self.assertIn("128", self.merge(128.0, None)["bpm_conflict"])
        self.assertIsNone(self.merge(141.0, None)["bpm_conflict"])

    def test_without_estimate(self):
        self.assertEqual(self.merge(128.0, "Cmin", None)["key"], "Cmin")
        self.assertIsNone(self.merge(128.0, None, None))


class DetectTest(unittest.TestCase):

    def detect(self, tags, error):
        with mock.patch.multiple(
            auto_beat_info, messagebox=mock.DEFAULT,
            read_audio_tags=mock.Mock(return_value=tags),
            estimate_beat_info=mock.Mock(side_effect=error),
            ask_confirmation=mock.Mock(return_value=(128, "Cmin")),
        ) as mocks, mock.patch("builtins.print"):
            answer = auto_beat_info.detect_beat_info(
                None, "ffmpeg", "My Beat.mp3", ValueError("no BPM"), "ffprobe"
            )
            return answer, mocks["messagebox"].showerror.called

    def test_tags_are_enough_without_analysis(self):
        for error in (ImportError("numpy"), RuntimeError("")):
            answer, failed = self.detect({"bpm": 128.0, "key": "Cmin"}, error)

            self.assertEqual(answer, (("My Beat", 128, "Cmin"), None))
            self.assertFalse(failed)

    def test_one_tag_is_not_enough(self):
        for error in (ImportError("numpy"), RuntimeError("")):
            answer, failed = self.detect({"bpm": 128.0, "key": None}, error)

            self.assertEqual(answer, (None, None))
            self.assertTrue(failed)


if __name__ == "__main__":
    unittest.main()
