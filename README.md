# YT-Video-Maker

A small Python tool that speeds up the creation of YouTube videos for beatmakers, whether Shorts or full-length uploads. It is built around two goals: as few manual steps as possible, and as little waiting as possible.

Current Workflow:

You give it a finished beat, the artwork and optionally a screen recording with auto scrolling enabled. It produces the full-length video, a matching Short and the video description.

[How to use it](#usage)

## What it does
- Attempts to localize all the material for your videos automatically in the beat folder.
- Renders a 1920x1080 video from your artwork and the complete beat.
- Creates a 1280x720 (resolution can be changed) | Thumbnail based on your Artwork (if the image doesn't fit it creates black borders).
- Cuts the Short audio by bars instead of timestamps ("bar 9 to bar 17"), with optional lead-in, lead-out and fade.
- Crops a vertical 1080x1920 Short from a 16:9 recording. A preview frame with an overlay shows what the crop will include.
- Aligns the recording with the beat automatically when the beat is audible in it.
- Builds the YouTube description from a template.
- Asks for everything up front, then runs without further input and opens the output folder when it is done.

## Requirements

- Windows. FFmpeg lookup currently relies on ffmpeg.exe and the where command.
- FFmpeg and FFprobe
- Python 3.8 or newer (Tkinter is included in the python.org installer)
- numpy, only needed for the automatic alignment

## Setup

1. Install the Python dependencies:

   ```
   pip install -r requirements.txt
   ```

2. Download FFmpeg and place `ffmpeg.exe` and `ffprobe.exe` next to `main.py`. If both are already in your `PATH`, this step is not needed.

3. Create a `shorts.txt` in the folder where the beat is. It is the template for the description (see [Description template](#description-template)). If the file is missing, the program asks you to select it.

## Usage

```
python main.py
```

1. Select the beat. The file name has to contain the beat name, BPM and key (see below).
2. Select the artwork.
3. Select the recording for the Short. Cancel this dialog to skip the Short video.
4. Enter the start and end bar. If you selected a recording, adjust the crop with the slider.
5. Wait. The output folder opens when everything is finished.

Cancelling any other dialog stops the run, and the program tells you why.

### File names

The beat is read from the file name. These formats work:

```
MyBeat 140 Fmin.mp3
MyBeat Fmin 140.mp3
MyBeat 140bpm Fmin.mp3
```

Everything before the BPM and key becomes the beat name, so `Dark Trap 140 Fmin.mp3` produces a beat called "Dark Trap".

### Bars

Bar 1 starts at 0:00 of the beat, and the time signature defaults to 4/4. The cut runs from the start of the start bar to the start of the end bar, so bar 9 to 17 is 8 bars.

If your beat has silence before the first bar, set `BAR_OFFSET_SECONDS` in `config.py`.

## Output

Everything is written to a folder named after the beat, next to the beat file.

| File | Content |
| --- | --- |
| `<name>_TYPE_BEAT.mp4` | 1920x1080 video with the artwork and the full beat |
| `<name>_SHORT.mp3` | The selected bars of the beat |
| `<name>_SHORT_VIDEO.mp4` | 1080x1920 Short from the recording, without audio |
| `<name>_SHORT_VIDEO_SYNCED.mp4` | Short cut to the selected bars, with the beat audio (only if the alignment worked) |
| `<name>_SHORT_VIDEO_SYNCED_ALT1.mp4`, `_ALT2` | Alternative cuts, see below |
| `YOUTUBE.txt` | The finished description |

The plain Short video is always created without audio, so you can combine it with the Short MP3 in your editor. The synced version is a shortcut for the case where the program could do that for you.

### Automatic alignment

If the recording contains the beat, the program compares both audio tracks and finds where the recording sits inside the beat. It then cuts the video to your bars and attaches the clean audio from the beat file.

It falls back to the manual workflow, and tells you why, if the recording has no audio, the audio is silent, the beat cannot be recognized, the recording does not cover the selected bars, or numpy is not installed.

Loop-based beats repeat, so the same audio fits at several positions. The program then renders its best guess plus up to two alternatives (`_ALT1`, `_ALT2`) and lists them in the summary. By default it assumes the recording starts at your start bar. If you usually record from bar 1 instead, set `SYNC_ASSUME_RECORDING_STARTS = "beat"`.

Check the first synced result before uploading it.

## Description template

`YOUTUBE.txt` is assembled from three parts:

```
BEFORE_TIMESTAMPS
<contents of shorts.txt>
AFTER_TIMESTAMPS
```

`BEFORE_TIMESTAMPS` and `AFTER_TIMESTAMPS` are set in `config.py`, empty parts are skipped. The word `BEATNAME` is replaced with the beat name in all three parts.

```python
BEFORE_TIMESTAMPS = """
BEATNAME | Free Type Beat
Credit: prod. by YourName
"""
```

## Configuration

All settings live in `config.py` and are commented there. The ones you are most likely to change:

| Setting | Default | Description |
| --- | --- | --- |
| `LEAD_IN_BARS` | `0` | Bars the Short starts before the entered start bar |
| `LEAD_OUT_BARS` | `0` | Bars the Short continues after the entered end bar |
| `FADE_IN_MS`, `FADE_OUT_MS` | `30` | Fade at the start and end of the Short audio, `0` disables it |
| `SHORT_CROP_POSITION` | `0.0` | Start value of the crop slider, from -1 (left) to 1 (right) |
| `BEATS_PER_BAR` | `4` | Beats per bar |
| `BAR_OFFSET_SECONDS` | `0.0` | Seconds before bar 1 begins |
| `CRF` | `18` | Video quality, lower is better and larger |
| `AUDIO_BITRATE` | `320k` | Bitrate of the audio output |
| `SYNC_ASSUME_RECORDING_STARTS` | `"bars"` | Which guess to prefer for loop beats |

## Project structure

```
main.py             Entry point and overall flow
config.py           All settings
settings_dialog.py  Bar input and crop preview window
media_creator.py    Full video, Short audio and Short video
audio_sync.py       Audio alignment of recording and beat
beat_info.py        File name parsing and description template
ffmpeg_tools.py     Finding and running FFmpeg
time_utils.py       Time and bar conversion
```

## Notes

- The plain Short video always uses the full recording. It is only trimmed to the selected bars in the synced version.
- If the recording is narrower than 9:16, it is cropped at the top and bottom instead, and the crop slider is disabled.
