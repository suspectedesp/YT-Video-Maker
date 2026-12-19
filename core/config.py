"""Zentrale Einstellungen für den Type Beat Video Maker."""

import os

# Ordner, in dem alle Skript-Dateien liegen
# (hier werden auch ffmpeg.exe, ffprobe.exe und shorts.txt gesucht)
BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------
# Videoformate
# ------------------------------------------------------------

NORMAL_WIDTH = 1920
NORMAL_HEIGHT = 1080

SHORT_WIDTH = 1080
SHORT_HEIGHT = 1920

# ------------------------------------------------------------
# Encoding
# ------------------------------------------------------------

VIDEO_CODEC = "libx264"
AUDIO_CODEC = "aac"

CRF = 18
AUDIO_BITRATE = "320k"

# ------------------------------------------------------------
# Takte (Bars)
# ------------------------------------------------------------
# Start und Ende der Short-MP3 werden in Bars angegeben.
# Bar 1 beginnt bei 0:00 des Beats.
#
# BEATS_PER_BAR:      Schläge pro Takt (4 = 4/4-Takt)
# BAR_OFFSET_SECONDS: Falls dein Beat nicht exakt bei 0:00 mit Bar 1
#                     beginnt (z.B. kurze Stille am Anfang), hier die
#                     Sekunden bis zum Beginn von Bar 1 eintragen.
# ------------------------------------------------------------

BEATS_PER_BAR = 4
BAR_OFFSET_SECONDS = 0.0

# ------------------------------------------------------------
# Short Video Crop
# ------------------------------------------------------------
# Startwert für die horizontale Position des 9:16 Ausschnitts.
# Im Eingabefenster kann sie per Regler geändert werden.
#
#  0.0 = Mitte
# -1.0 = ganz links
# +1.0 = ganz rechts
# ------------------------------------------------------------

SHORT_CROP_POSITION = 0.0

# ------------------------------------------------------------
# Automatisches Ausrichten (Auto-Sync)
# ------------------------------------------------------------
# Wenn im MKV der Beat zu hören ist, wird er mit der Beat-Datei
# verglichen, um das Video passend zuzuschneiden.
#
# SYNC_SAMPLE_RATE:           Abtastrate für den Vergleich (Hz)
# SYNC_SILENCE_RMS:           darunter gilt der MKV-Ton als stumm
# SYNC_MIN_CONFIDENCE:        so ähnlich müssen Beat und MKV-Ton
#                             mindestens sein (0 bis 1)
# SYNC_AMBIGUOUS_RATIO:       passt der Ton an einer weiteren Stelle
#                             mindestens so gut (Anteil des besten
#                             Treffers), gilt sie als gleichwertiger
#                             Kandidat. Das passiert bei Loops: Der
#                             Beat wiederholt sich, also passt der Ton
#                             an mehreren Stellen.
# SYNC_MAX_VARIANTS:          so viele Varianten werden bei mehreren
#                             Kandidaten höchstens gerendert (die erste
#                             ist die wahrscheinlichste).
# ------------------------------------------------------------

# SYNC_ASSUME_RECORDING_STARTS:
#   Wenn sich der Beat wiederholt, kann der Ton nicht sagen, welche
#   Wiederholung gemeint ist. Dann wird geraten, wo die Aufnahme beginnt:
#     "bars" = am gewählten Start-Bar (das MKV ist der Clip für den Short)
#     "beat" = am Anfang des Beats (Aufnahme lief ab Bar 1 mit)
#   Die anderen Möglichkeiten werden als zusätzliche Varianten (ALT)
#   mitgerendert.
# ------------------------------------------------------------

SYNC_ASSUME_RECORDING_STARTS = "bars"
SYNC_SAMPLE_RATE = 8000
SYNC_SILENCE_RMS = 0.001
SYNC_MIN_CONFIDENCE = 0.30
SYNC_AMBIGUOUS_RATIO = 0.95
SYNC_MAX_VARIANTS = 3

""" 
# ------------------------------------------------------------
# Youtube Description
# ------------------------------------------------------------


before_timestamps = 
"""

"""

after_timestamps =
"""

"""

 """