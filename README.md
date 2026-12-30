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
- Reads BPM and key from the file tags, or estimates them from the audio, if they are not in the file name.
- Builds the YouTube description from a template.
- Shows everything in one window: previews, a waveform to select the bars, and the progress. Rendering then runs without further input and can be cancelled. The output folder opens when it is done.

## Requirements

- Windows, Linux or macOS
- FFmpeg and FFprobe
- Python 3.8 or newer with Tkinter (included in the python.org installer; Debian/Ubuntu: `sudo apt install python3-tk`)
- CustomTkinter 6 for the window. The setup script installs it.
- numpy, only needed for the automatic alignment, the BPM/key estimation and the waveform. The setup script installs it.

## Setup

1. Run the setup script. It checks Python and Tkinter, installs the Python packages into a `.venv` folder and tells you if FFmpeg is missing.

   - Windows: double-click `setup.bat`
   - Linux/macOS: `./setup.sh`

2. If FFmpeg is missing, install it:

   - Windows: `winget install Gyan.FFmpeg`
   - macOS: `brew install ffmpeg`
   - Debian/Ubuntu: `sudo apt install ffmpeg`

   Or place `ffmpeg` and `ffprobe` (on Windows `ffmpeg.exe` and `ffprobe.exe`) next to `main.py`. That copy is used before the one in your `PATH`.

3. Create a `shorts.txt`. It is the template for the description (see [Description template](#description-template)). The program looks for it next to `main.py` first, then in `core/`, then in the folder of the beat. If it is in none of them, but the beat folder has other text files, the program shows them and asks which one is your `shorts.txt`. You can also select any other file in the window.

   To use a different `shorts.txt` per beat, keep it only in the beat folders.

### After an update

Run `setup.bat` or `./setup.sh` again. New versions may need additional packages.

### Manual setup

Instead of running the setup script, you can install the packages yourself and start the program with `python main.py`:

```
pip install -r requirements.txt
```

## Usage

Start the program with `run.bat` (Windows) or `./run.sh` (Linux/macOS).

`run.bat` starts the program without a console window. Its output goes to `logs/log_<date>.txt` instead, one file per day. If something goes wrong, look there first. To see the output directly, run `.venv\Scripts\python main.py` in a terminal.

1. Choose the beat (`Ctrl+O`, on macOS `Cmd+O`). BPM and key are read from the file name, the file tags or estimated (see below). You can correct them in the window.
2. First tab: check the recording for the Short. The best match from the beat folder is already selected, the menu offers the others, "No video" (skips the Short video) and "Choose file…". Drag the frame in the large preview, or use the slider, to choose what the Short shows. Then press "Next".
3. Second tab: check BPM, key and the artwork.
4. Select the bars of the Short: drag the edges or the middle of the selection in the waveform (hold `Shift` for quarter bars), or type the start and end bar.
5. Press "Create". `Enter` presses "Next" and "Create" as well. If the button is inactive, the text next to it tells you what is missing.

The window shows the progress of every step. "Cancel" stops the rendering and brings you back to your inputs, files that were already finished stay in the output folder. At the end you can open the files, copy the description or start with the next beat.

### File names

The beat is read from the file name. These formats work:

```
MyBeat 140 Fmin.mp3
MyBeat Fmin 140.mp3
MyBeat 140bpm Fmin.mp3
MyBeat Fmin 140 bpm.mp3
```

Everything before the BPM and key becomes the beat name, so `Dark Trap 140 Fmin.mp3` produces a beat called "Dark Trap".

If the BPM and key are missing, they are read from the file tags (FL Studio, for example, stores the BPM in its MP3s). Values that are not in the tags are estimated from the audio. The window shows where each value comes from and lets you correct it. The whole file name then becomes the beat name. Please check estimated values, especially the key: the tempo can be off by a factor of 2 (70 instead of 140), and a minor key can be mixed up with its relative major.

### Bars

Bar 1 starts at 0:00 of the beat, and the time signature defaults to 4/4. The cut runs from the start of the start bar to the start of the end bar, so bar 9 to 17 is 8 bars.

YouTube accepts Shorts up to 3 minutes. The window warns you if your selection is longer, but you can still create it.

If your beat has silence before the first bar, set `BAR_OFFSET_SECONDS` in `core/config.py`.

## Output

Everything is written to a folder named after the beat, next to the beat file.

| File | Content |
| --- | --- |
| `<name>_TYPE_BEAT.mp4` | 1920x1080 video with the artwork and the full beat |
| `<name>_SHORT.mp3` | The selected bars of the beat |
| `<name>_THUMBNAIL.jpg` | 1280x720 thumbnail from the artwork, under 2 MB |
| `<name>_SHORT_VIDEO.mp4` | 1080x1920 Short from the full recording, without audio (only if the alignment did not work, or if `ALWAYS_CREATE_FULL_SHORT` is on) |
| `<name>_SHORT_VIDEO_SYNCED.mp4` | Short cut to the selected bars, with the beat audio (only if the alignment worked) |
| `<name>_SHORT_VIDEO_SYNCED_ALT1.mp4`, `_ALT2` | Alternative cuts, see below |
| `YOUTUBE.txt` | The finished description |

Videos and the Short MP3 are only replaced when the new version is complete. Shorts of an earlier run that were not replaced stay in the folder, and the program lists them at the end.

If the alignment works, the synced Short is finished and replaces the plain one, which saves a whole video encode. Otherwise you get the plain Short without audio, to combine with the Short MP3 in your editor. Set `ALWAYS_CREATE_FULL_SHORT = True` to always get both.

### Automatic alignment

If the recording contains the beat, the program compares both audio tracks and finds where the recording sits inside the beat. It then cuts the video to your bars and attaches the clean audio from the beat file.

It falls back to the manual workflow, and tells you why, if the recording has no audio, the audio is silent, the beat cannot be recognized, the recording does not cover the selected bars, or numpy is not installed.

The recording may start before the beat or run past its end, as long as at least half of it (or of the beat, if that is shorter) overlaps.

Loop-based beats repeat, so the same audio fits at several positions. The program then renders its best guess plus up to two alternatives (`_ALT1`, `_ALT2`) and lists them in the summary. By default it assumes the recording starts at your start bar. If you usually record from bar 1 instead, set `SYNC_ASSUME_RECORDING_STARTS = "beat"`.

Check the first synced result before uploading it.

## Estimating BPM and key for many beats

`analyze_beats.py` estimates BPM and key for several beats at once, shows a table and saves a CSV file next to the first beat. It needs numpy.

```
python analyze_beats.py                        choose files in a window
python analyze_beats.py "D:\Beats"             all audio files in a folder
python analyze_beats.py "D:\Beats" --calibrate
```

If you used the setup script, start it with the Python from `.venv`: `.venv\Scripts\python analyze_beats.py` on Windows, `.venv/bin/python analyze_beats.py` on Linux/macOS.

Beats without BPM and key in the file name get a name suggestion, using the file tags first. For the others, the audio estimate is compared with the file name. `--calibrate` uses these beats to find the settings that fit your music best and prints the `ANALYSIS_*` lines for `core/config.py`.

## Description template

`YOUTUBE.txt` is assembled from three parts:

```
BEFORE_TIMESTAMPS
<contents of shorts.txt>
AFTER_TIMESTAMPS
```

You can enter `BEFORE_TIMESTAMPS` and `AFTER_TIMESTAMPS` in the window ("Settings") or in `core/config.py`. Both are empty by default, and empty parts are skipped. The word `BEATNAME` is replaced with the beat name in all three parts.

```python
BEFORE_TIMESTAMPS = """
BEATNAME | Free Type Beat
Credit: prod. by YourName
"""
```

## Configuration

The button "Settings", on the start page and next to the tabs, changes the most common settings for all beats: the description text, `LEAD_IN_BARS`, `LEAD_OUT_BARS`, `SYNC_ASSUME_RECORDING_STARTS`, `ALWAYS_CREATE_FULL_SHORT` and `THUMBNAIL_MODE`. They apply immediately and are saved in `user_settings.json`. A value from there wins over `core/config.py`.

All settings and their defaults are in `core/config.py` and are commented there. The ones you are most likely to change:

| Setting | Default | Description |
| --- | --- | --- |
| `LEAD_IN_BARS` | `1` | Bars the Short starts before the entered start bar |
| `LEAD_OUT_BARS` | `0` | Bars the Short continues after the entered end bar |
| `FADE_IN_MS`, `FADE_OUT_MS` | `30` | Fade at the start and end of the Short audio, `0` disables it |
| `SHORT_CROP_POSITION` | `0.0` | Start value of the crop slider, from -1 (left) to 1 (right) |
| `BEATS_PER_BAR` | `4` | Beats per bar |
| `BAR_OFFSET_SECONDS` | `0.0` | Seconds before bar 1 begins |
| `CRF` | `18` | Video quality, lower is better and larger |
| `AUDIO_BITRATE` | `320k` | Bitrate of the audio output |
| `SYNC_ASSUME_RECORDING_STARTS` | `"bars"` | Which guess to prefer for loop beats |
| `ALWAYS_CREATE_FULL_SHORT` | `False` | Create the plain Short even if the alignment worked |

## Project structure

```
main.py                  Entry point
analyze_beats.py         Starts the BPM/key analysis for many beats
setup.bat, setup.sh      One-step setup
run.bat, run.sh          Start the program
core/
  config.py              All settings and their defaults
  app_window.py          Main window
  crop_view.py           Preview and crop selection
  waveform_view.py       Waveform with the bar selection
  progress_view.py       Progress page
  result_view.py         Page with the created files
  popup.py               Base for the popups
  settings_dialog.py     Settings in the window
  user_settings.py       Loads and saves these settings
  shorts_dialog.py       Asks which text file is the shorts.txt
  theme.py               Colors, fonts and basic widgets
  window_state.py        Remembers the window size
  background.py          Background threads for the window
  beat_loader.py         Loads everything about a beat
  render_job.py          Creates all files, independent steps in parallel
  bar_range.py           Checks and converts the bars
  waveform.py            Waveform calculations
  file_finder.py         Finds artwork and video
  auto_beat_info.py      BPM and key from tags or audio
  audio_tags.py          BPM and key from the file tags
  key_names.py           Names of notes and keys
  beat_info.py           File name parsing and description template
  media_creator.py       Thumbnail, full video, Short audio and Short video
  audio_sync.py          Audio alignment of recording and beat
  synced_short.py        Aligned Short and its alternatives
  summary.py             Created files and final summary
  beat_analysis.py       BPM and key estimation
  analyze_beats.py       Analysis of many beats
  calibration.py         Finds the best analysis settings
  ffmpeg_tools.py        Finding and running FFmpeg
  time_utils.py          Time and bar conversion
  log_file.py            Log file for a start without a console
  ui_utils.py            Opens files and folders
tests/                   Run with: python -m unittest discover -s tests -v
```

## Notes

- The plain Short video always uses the full recording. It is only trimmed to the selected bars in the synced version.
- If the recording is narrower than 9:16, it is cropped at the top and bottom instead, and the crop slider is disabled.
