"""Collect everything the main window needs to know about a beat."""

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .auto_beat_info import BeatInfoError, Number, suggest_beat_info
from .beat_info import get_beat_info, locate_shorts_file
from .config import AUTO_FIND_FILES, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from .ffmpeg_tools import get_media_duration
from .file_finder import find_candidates


@dataclass
class BeatData:
    """known:       BPM and key from the file name
    suggestion:  result of merge_values if the file name has no BPM and key
    note:        reason if BPM and key could not be found at all
    images, videos: candidates from the beat folder, best first
    shorts_file: None if there is no shorts.txt
    text_files:  only then, other text files from the beat folder
    """

    audio_file: str
    name: str
    known: Optional[Tuple[Number, str]]
    suggestion: Optional[Dict[str, Any]]
    note: Optional[str]
    duration: float
    images: List[str]
    videos: List[str]
    shorts_file: Optional[str]
    text_files: List[str]


def load_beat(ffmpeg: str, ffprobe: str, audio_file: str) -> BeatData:
    """Takes a few seconds if BPM and key have to be estimated.

    Raises RuntimeError if the audio file cannot be read.
    """
    # First, so that an unreadable file fails before the slow analysis
    duration = get_media_duration(ffprobe, audio_file)

    known = suggestion = note = None

    try:
        name, bpm, key = get_beat_info(audio_file)
        known = (bpm, key)
    except ValueError as filename_error:
        name = os.path.splitext(os.path.basename(audio_file))[0]

        try:
            suggestion = suggest_beat_info(
                ffmpeg, ffprobe, audio_file, filename_error
            )
        except BeatInfoError as error:
            note = str(error)

    folder = os.path.dirname(audio_file)
    shorts_file = locate_shorts_file(folder)
    images = []
    videos = []
    text_files = []

    if AUTO_FIND_FILES:
        images = find_candidates(folder, IMAGE_EXTENSIONS, name)
        videos = find_candidates(folder, VIDEO_EXTENSIONS, name)

        if shorts_file is None:
            text_files = find_candidates(folder, (".txt",), name)

    return BeatData(
        audio_file=audio_file,
        name=name,
        known=known,
        suggestion=suggestion,
        note=note,
        duration=duration,
        images=images,
        videos=videos,
        shorts_file=shorts_file,
        text_files=text_files,
    )
