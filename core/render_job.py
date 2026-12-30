"""Create all files for one beat (no window needed)."""

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from .beat_info import create_youtube_file
from .config import ALWAYS_CREATE_FULL_SHORT, SYNC_MAX_VARIANTS
from .ffmpeg_tools import RenderCancelled, RunControl, get_media_duration
from .media_creator import (
    create_normal_video,
    create_short_from_mkv,
    create_short_mp3,
    create_thumbnail,
)
from .summary import RenderResult
from .synced_short import SyncResult, alt_path, try_synced_short
from .time_utils import StepTimer

STEP_LABELS = {
    "description": "Description",
    "thumbnail": "Thumbnail",
    "video": "Full video",
    "short_audio": "Short audio",
    "align": "Aligned Short",
    "short_video": "Short without audio",
}

RECORDING_STEPS = ("align", "short_video")


@dataclass
class Inputs:
    """Everything the user has chosen. mkv_file is "" without a recording."""

    audio_file: str
    beat_name: str
    bpm: Union[int, float]
    image_file: str
    mkv_file: str
    shorts_file: str
    settings: Dict[str, Any]


class RenderError(Exception):
    """A step failed. title and message are meant for the user."""

    def __init__(self, title: str, message: str):
        super().__init__(f"{title}: {message}")
        self.title = title
        self.message = message


def plan_steps(has_recording: bool) -> List[str]:
    """The steps that render will go through, in this order."""
    return [
        step for step in STEP_LABELS
        if has_recording or step not in RECORDING_STEPS
    ]


def get_output_folder(inputs: Inputs) -> str:
    """Folder named after the beat, next to the beat file."""
    return os.path.join(os.path.dirname(inputs.audio_file), inputs.beat_name)


def read_duration(ffprobe: str, media_file: str) -> Optional[float]:
    """Length in seconds, None if unknown (only needed for the progress)."""
    try:
        return get_media_duration(ffprobe, media_file)
    except Exception:
        return None


def ignore_step(step: str, state: str, detail: str) -> None:
    pass


def render(ffmpeg: str, ffprobe: str, inputs: Inputs,
           on_step: Callable[[str, str, str], None] = ignore_step,
           control: Optional[RunControl] = None) -> RenderResult:
    """Create all files.

    on_step(step, state, detail) is called with a step from STEP_LABELS and
    the state "running", "done" or "skipped" (detail is the reason). The step
    that RenderError is about stays "running". If a second one failed at the
    same time, it is reported as "failed".

    Raises RenderError if a step failed, RenderCancelled if control was
    cancelled.
    """
    audio_file = inputs.audio_file
    beat_name = inputs.beat_name
    mkv_file = inputs.mkv_file
    settings = inputs.settings

    # --- Output folder & file names --------------------------

    output_folder = get_output_folder(inputs)

    try:
        os.makedirs(output_folder, exist_ok=True)
    except OSError as error:
        raise RenderError("Output Folder Error", str(error)) from error

    print(f"\nOutput folder:\n{output_folder}")

    normal_output = os.path.join(output_folder, f"{beat_name}_TYPE_BEAT.mp4")
    short_mp3_output = os.path.join(output_folder, f"{beat_name}_SHORT.mp3")
    short_video_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO.mp4")
    synced_output = os.path.join(output_folder, f"{beat_name}_SHORT_VIDEO_SYNCED.mp4")
    thumbnail_output = os.path.join(output_folder, f"{beat_name}_THUMBNAIL.jpg")

    # Time measurement starts here, after all inputs have been given
    timer = StepTimer()

    def start(step: str) -> None:
        if control is not None:
            control.check()

        on_step(step, "running", "")

    def run_step(step: str, timer_name: str, error_title: str,
                 work: Callable[[], Any]) -> Any:
        start(step)

        try:
            with timer.step(timer_name):
                result = work()
        except RenderCancelled:
            raise
        except Exception as error:
            raise RenderError(error_title, str(error)) from error

        on_step(step, "done", "")

        return result

    def run_parallel(steps: List[Tuple[str, str, str, Callable[[], Any]]],
                     stop_all: Callable[[], None]) -> None:
        """Run steps that do not need each other at the same time.

        steps: (step, timer_name, error_title, work), as for run_step
        stop_all is called after a failure, so that nobody has to wait for
        the remaining steps.
        """
        def timed(timer_name: str, work: Callable[[], Any]) -> None:
            with timer.step(timer_name):
                work()

        for step, *_ in steps:
            start(step)

        failure = None
        stopped = []

        with ThreadPoolExecutor(max_workers=len(steps)) as executor:
            futures = {
                executor.submit(timed, timer_name, work): (step, error_title)
                for step, timer_name, error_title, work in steps
            }

            for future in as_completed(futures):
                step, error_title = futures[future]
                error = future.exception()

                if error is None:
                    on_step(step, "done", "")
                    continue

                stop_all()

                if isinstance(error, RenderCancelled):
                    stopped.append(step)
                elif failure is None:
                    failure = RenderError(error_title, str(error))
                    failure.__cause__ = error
                else:
                    on_step(step, "failed", str(error))

        if failure is not None:
            for step in stopped:
                on_step(step, "skipped", "Stopped, because another step failed")

            raise failure

        if stopped:
            raise RenderCancelled()

    # --- YOUTUBE.txt -----------------------------------------

    youtube_file, youtube_warnings = run_step(
        "description", "YOUTUBE.txt", "YOUTUBE.txt Error",
        lambda: create_youtube_file(
            inputs.shorts_file, output_folder, beat_name
        ),
    )

    # --- Thumbnail, normal video and Short MP3 ---------------
    # They only need the artwork and the beat, so they run in parallel.

    beat_duration = None if control is None else read_duration(ffprobe, audio_file)

    # Own controls: a failed step stops the others without looking like a
    # cancellation by the user. Only the video, which takes the longest,
    # moves the progress bar.
    audio_control = RunControl(parent=control)
    video_control = RunControl(
        cancelled=audio_control.cancelled, parent=control
    )

    if control is not None:
        video_control.on_progress = control.on_progress

    run_parallel([
        (
            "thumbnail", "Thumbnail", "Thumbnail Error",
            lambda: create_thumbnail(
                ffmpeg, inputs.image_file, thumbnail_output
            ),
        ),
        (
            "video", "Normal video", "Normal Video Error",
            lambda: create_normal_video(
                ffmpeg, inputs.image_file, audio_file, normal_output,
                beat_duration, video_control,
            ),
        ),
        (
            "short_audio", "Short MP3", "Short MP3 Error",
            lambda: create_short_mp3(
                ffmpeg, audio_file, short_mp3_output,
                settings["start_time"], settings["end_time"], audio_control,
            ),
        ),
    ], stop_all=audio_control.cancelled.set)

    # --- Auto-align first (only if the beat is audible in the MKV) ---

    sync = SyncResult()

    if mkv_file:
        start("align")

        sync = try_synced_short(
            ffmpeg, ffprobe, mkv_file, audio_file, synced_output, settings,
            inputs.bpm, timer, control,
        )

        if sync.problem:
            print(f"\nAuto-align skipped: {sync.problem}")
            on_step("align", "skipped", sync.problem)
        else:
            on_step("align", "done", "")

    # --- Full-length Short without audio ---------------------
    # Only needed if the alignment didn't work (manual alignment in
    # DaVinci), or if ALWAYS_CREATE_FULL_SHORT is on in config.py.

    has_short_video = False

    if mkv_file:
        if sync.files and not ALWAYS_CREATE_FULL_SHORT:
            print(
                "\nFull-length Short without audio skipped: the aligned "
                "Short replaces it (ALWAYS_CREATE_FULL_SHORT in config.py)."
            )
            on_step(
                "short_video", "skipped", "Not needed, the aligned Short replaces it"
            )
        else:
            run_step(
                "short_video", "Short video (full length, no audio)",
                "Short Video Error",
                lambda: create_short_from_mkv(
                    ffmpeg, ffprobe, mkv_file, short_video_output,
                    settings["crop_position"], control,
                ),
            )

            has_short_video = True

    # --- Shorts of an earlier run ----------------------------
    # They are not deleted, but the summary mentions them.

    created = [path for path, _, _ in sync.files]

    if has_short_video:
        created.append(short_video_output)

    possible = [short_video_output, synced_output] + [
        alt_path(synced_output, number)
        for number in range(1, SYNC_MAX_VARIANTS)
    ]
    old_files = [
        path for path in possible
        if path not in created and os.path.isfile(path)
    ]

    return RenderResult(
        output_folder=output_folder,
        normal_video=normal_output,
        short_mp3=short_mp3_output,
        short_video=short_video_output if has_short_video else None,
        thumbnail=thumbnail_output,
        youtube_file=youtube_file,
        youtube_warnings=youtube_warnings,
        settings=settings,
        sync=sync,
        timer=timer,
        old_files=old_files,
    )
