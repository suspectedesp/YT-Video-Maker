"""Central settings for the Type Beat Video Maker.

These are the defaults. The settings that can be changed in the window are
saved in user_settings.json, and a value from there wins over this file.
"""

import os

# FFmpeg, FFprobe and shorts.txt are looked up in the project folder (next to
# main.py) first, then in core/, where older versions expected them.
CORE_FOLDER = os.path.dirname(os.path.abspath(__file__))
BASE_FOLDER = os.path.dirname(CORE_FOLDER)

# ------------------------------------------------------------
# Input files
# ------------------------------------------------------------
# Accepted file types (FFmpeg converts everything; the results are
# always MP4 / MP3 / JPG, which is what YouTube wants).
#
# AUTO_FIND_FILES: after you pick the beat, look for artwork and video
#                  in the same folder and ask "is this the right one?"
#                  (with preview). If there are several, you choose.
#                  False = always use the normal file selection.
# ------------------------------------------------------------

AUTO_FIND_FILES = True

AUDIO_EXTENSIONS = (
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus",
    ".aiff", ".aif", ".wma",
)

IMAGE_EXTENSIONS = (
    ".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff",
)

VIDEO_EXTENSIONS = (
    ".mkv", ".mp4", ".mov", ".webm", ".avi", ".m4v",
    ".ts", ".mts", ".m2ts", ".flv", ".wmv",
)

# ------------------------------------------------------------
# Video formats
# ------------------------------------------------------------

NORMAL_WIDTH = 1920
NORMAL_HEIGHT = 1080

SHORT_WIDTH = 1080
SHORT_HEIGHT = 1920

# ------------------------------------------------------------
# YouTube thumbnail
# ------------------------------------------------------------
# A 1280x720 JPG is created from the artwork.
#
# THUMBNAIL_MODE:      "fit"  = whole artwork visible, black bars at the
#                               sides (like the normal video)
#                      "fill" = artwork fills the whole frame, the parts
#                               that don't fit are cropped (centered)
# THUMBNAIL_MAX_BYTES: YouTube allows max. 2 MB. If the file is larger,
#                      the quality is lowered step by step until it fits.
# ------------------------------------------------------------

THUMBNAIL_WIDTH = 1280
THUMBNAIL_HEIGHT = 720
THUMBNAIL_MODE = "fit"
THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024

# ------------------------------------------------------------
# Encoding
# ------------------------------------------------------------

VIDEO_CODEC = "libx264"
AUDIO_CODEC = "aac"

CRF = 18
AUDIO_BITRATE = "320k"

# ------------------------------------------------------------
# Normal video (still image + beat)
# ------------------------------------------------------------
# The picture never changes, so there is no need to encode 25 identical
# frames per second. A low frame rate is much faster (about 4x in a test)
# and gives a smaller file. YouTube accepts such videos without problems.
#
# STILL_FPS:    frames per second of the normal video (25 = as before)
# STILL_PRESET: x264 speed preset (veryfast, fast, medium, slow ...).
#               The image is static, so a fast preset costs no visible
#               quality.
# ------------------------------------------------------------

STILL_FPS = 2
STILL_PRESET = "veryfast"

# ------------------------------------------------------------
# Time measurement
# ------------------------------------------------------------
# SHOW_TIMING: show how long each step took (in the console and in the
#              final window). The measurement starts after all inputs
#              have been given.
#              True = show it, False = don't show it
# ------------------------------------------------------------

SHOW_TIMING = False

# ------------------------------------------------------------
# Bars
# ------------------------------------------------------------
# Start and end of the short MP3 are given in bars. Bar 1 starts at 0:00.
#
# BEATS_PER_BAR:      beats per bar (4 = 4/4 time)
# BAR_OFFSET_SECONDS: seconds until bar 1 begins, if the beat doesn't
#                     start exactly at 0:00 (e.g. silence at the start)
# ------------------------------------------------------------

BEATS_PER_BAR = 4
BAR_OFFSET_SECONDS = 0.0

# ------------------------------------------------------------
# Lead-in
# ------------------------------------------------------------
# Bars BEFORE the entered start bar at which the short begins.
# Clamped to bar 1. Half bars are allowed (e.g. 0.5).
#
# Example: chorus at bar 9, end bar 17, LEAD_IN_BARS = 2
#          -> short runs from bar 7 to bar 17.
# ------------------------------------------------------------

LEAD_IN_BARS = 1

# ------------------------------------------------------------
# Lead-out
# ------------------------------------------------------------
# Bars AFTER the entered end bar that the short keeps running.
# Clamped to the end of the beat. Half bars are allowed (e.g. 0.5).
#
# Example: chorus bar 9 to 17, LEAD_IN_BARS = 2, LEAD_OUT_BARS = 1
#          -> short runs from bar 7 to bar 18.
# ------------------------------------------------------------

LEAD_OUT_BARS = 0

# ------------------------------------------------------------
# Fade in / out
# ------------------------------------------------------------
# Fade at the start and end of the short MP3 (and the audio of the
# aligned short video). Prevents clicks when the cut lands mid-tone.
#
# In milliseconds, 0 = off. 20-50 is barely audible, 200-500 is a
# clearly audible fade. Both values are reduced automatically for
# very short shorts.
# ------------------------------------------------------------

FADE_IN_MS = 30
FADE_OUT_MS = 30

# ------------------------------------------------------------
# Short video crop
# ------------------------------------------------------------
# Initial horizontal position of the 9:16 crop (adjustable via slider
# in the input window).
#
#  0.0 = center, -1.0 = far left, +1.0 = far right
# ------------------------------------------------------------

SHORT_CROP_POSITION = 0.0

# ------------------------------------------------------------
# Auto-sync
# ------------------------------------------------------------
# If the beat is audible in the MKV, it is matched against the beat
# file to crop the video accordingly.
#
# SYNC_SAMPLE_RATE:     sample rate used for matching (Hz)
# SYNC_SILENCE_RMS:     MKV audio below this level counts as silent
# SYNC_MIN_CONFIDENCE:  minimum similarity between beat and MKV audio (0-1)
# SYNC_AMBIGUOUS_RATIO: if the audio matches another position at least
#                       this well (fraction of the best match), it counts
#                       as an equal candidate. Happens with loops, where
#                       the beat repeats.
# SYNC_MAX_VARIANTS:    max. number of variants rendered when there are
#                       several candidates (the first is the most likely)
#
# SYNC_ASSUME_RECORDING_STARTS:
#   If the beat repeats, the audio can't tell which repetition is meant,
#   so the recording start is guessed:
#     "bars" = at the chosen start bar (the MKV is the clip for the short)
#     "beat" = at the start of the beat (recording ran from bar 1)
#   The other options are rendered as additional (ALT) variants.
#
# ALWAYS_CREATE_FULL_SHORT:
#   The alignment is tried first. If it works, the aligned Short (cut to
#   your bars, with beat audio) replaces the full-length Short without
#   audio, which saves a whole video encode. If the alignment is not
#   possible, the full-length Short is created as before (for manual
#   alignment in DaVinci).
#     False = full-length Short only if the alignment didn't work
#     True  = always create it as well (slower)
# ------------------------------------------------------------

ALWAYS_CREATE_FULL_SHORT = False
SYNC_ASSUME_RECORDING_STARTS = "bars"
SYNC_SAMPLE_RATE = 8000
SYNC_SILENCE_RMS = 0.001
SYNC_MIN_CONFIDENCE = 0.30
SYNC_AMBIGUOUS_RATIO = 0.95
SYNC_MAX_VARIANTS = 3

# ------------------------------------------------------------
# BPM and key estimation
# ------------------------------------------------------------
# Used if the file name contains no BPM and key, and by analyze_beats.py.
# "python analyze_beats.py <folder> --calibrate" suggests values that fit
# your own beats.
#
# ANALYSIS_BPM_MIN/MAX:  search range for the tempo
# ANALYSIS_PRIOR_CENTER: tempo that is preferred when several fit
# ANALYSIS_PRIOR_WIDTH:  how far other tempos may be away from it, in
#                        octaves (larger = weaker preference)
# ANALYSIS_KEY_PROFILE:  "ks", "temperley" or "both"
# ANALYSIS_BASS_WEIGHT:  bonus for keys whose root note is strong in the
#                        bass (0 = off)
# ANALYSIS_MINOR_BIAS:   fixed bonus for minor keys
# ANALYSIS_HPSS:         reduce the drums before looking for the key
# ANALYSIS_MAX_SECONDS:  only this much of the beat is analyzed
# ------------------------------------------------------------

ANALYSIS_BPM_MIN = 60.0
ANALYSIS_BPM_MAX = 200.0
ANALYSIS_PRIOR_CENTER = 130.0
ANALYSIS_PRIOR_WIDTH = 0.8
ANALYSIS_KEY_PROFILE = "ks"
ANALYSIS_BASS_WEIGHT = 0.1
ANALYSIS_MINOR_BIAS = 0.05
ANALYSIS_HPSS = True
ANALYSIS_MAX_SECONDS = 240

# Tempos outside this range are not accepted (file names, manual input)
BPM_LIMITS = (40, 300)

# Below this the key estimate counts as uncertain (distance to the second
# best key)
LOW_KEY_CONFIDENCE = 0.05

# ------------------------------------------------------------
# YouTube limits
# ------------------------------------------------------------
# When YOUTUBE.txt is created, the text is checked against these limits.
# If one is exceeded, a warning is shown at the end (the file is created
# anyway).
#
# YOUTUBE_MAX_DESCRIPTION: max. characters in the description
# YOUTUBE_MAX_HASHTAGS:    with more hashtags than this, YouTube ignores
#                          all of them
# SHORTS_MAX_SECONDS:      longer videos are not treated as Shorts (warning
#                          in the bar selection)
# ------------------------------------------------------------

YOUTUBE_MAX_DESCRIPTION = 5000
YOUTUBE_MAX_HASHTAGS = 60
SHORTS_MAX_SECONDS = 180

# ------------------------------------------------------------
# YouTube description
# ------------------------------------------------------------
# YOUTUBE.txt in the output folder is assembled as:
#
#     BEFORE_TIMESTAMPS
#     <contents of shorts.txt>      (the timestamps part)
#     AFTER_TIMESTAMPS
#
# Empty texts are skipped; parts are separated by a blank line.
# BEATNAME is replaced with the beat's name (from the file name) in
# all three parts. Texts go between triple quotes and may span
# multiple lines. Example:
#
# BEFORE_TIMESTAMPS = """
# BEATNAME | Free Type Beat
# Free to use with credit: prod. by YOURNAME
# """
# ------------------------------------------------------------

BEFORE_TIMESTAMPS = ""

AFTER_TIMESTAMPS = ""
