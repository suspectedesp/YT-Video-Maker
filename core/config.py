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
# Vorlauf (Lead-in)
# ------------------------------------------------------------
# Wie viele Bars VOR dem eingegebenen Start-Bar der Short beginnen soll.
# Den Start-Bar gibst du im Fenster an (z.B. Bar, an dem der Chorus
# beginnt), der Schnitt startet dann entsprechend früher.
#
#   LEAD_IN_BARS = 0   ->  Short beginnt genau am Start-Bar
#   LEAD_IN_BARS = 1   ->  Short beginnt 1 Bar davor
#   LEAD_IN_BARS = 2   ->  Short beginnt 2 Bars davor
#
# Beispiel: Chorus bei Bar 9, Ende Bar 17, LEAD_IN_BARS = 2
#           -> Short geht von Bar 7 bis Bar 17.
#
# Das Ende bleibt, wie eingegeben. Ist nicht genug Platz (z.B. Chorus
# bei Bar 2 und Vorlauf 2), beginnt der Short bei Bar 1.
# Auch halbe Bars sind möglich (z.B. 0.5).
# ------------------------------------------------------------

LEAD_IN_BARS = 1

# ------------------------------------------------------------
# Nachlauf (Lead-out)
# ------------------------------------------------------------
# Wie viele Bars NACH dem eingegebenen End-Bar der Short noch
# weiterlaufen soll (Gegenstück zum Vorlauf).
#
#   LEAD_OUT_BARS = 0   ->  Short endet genau am End-Bar
#   LEAD_OUT_BARS = 1   ->  Short läuft 1 Bar länger
#   LEAD_OUT_BARS = 2   ->  Short läuft 2 Bars länger
#
# Beispiel: Chorus von Bar 9 bis Bar 17, LEAD_IN_BARS = 2,
#           LEAD_OUT_BARS = 1  ->  Short geht von Bar 7 bis Bar 18.
#
# Ist nach dem Chorus nicht mehr genug Beat übrig, endet der Short
# am Ende des Beats. Auch halbe Bars sind möglich (z.B. 0.5).
# ------------------------------------------------------------

LEAD_OUT_BARS = 0

# ------------------------------------------------------------
# Ein- und Ausblenden (Fade)
# ------------------------------------------------------------
# Kurzes Ein- und Ausblenden am Anfang und Ende der Short-MP3 (und des
# Tons im ausgerichteten Short-Video). Verhindert das Knacken, das
# entsteht, wenn der Schnitt mitten in einem Ton liegt.
#
# Angabe in Millisekunden, 0 = aus.
#
#   20 bis 50    kaum hörbar, nur gegen das Knacken
#   200 bis 500  deutlich hörbares Ein-/Ausblenden
#
# Ist der Short sehr kurz, werden beide Werte automatisch verkleinert.
# ------------------------------------------------------------

FADE_IN_MS = 30
FADE_OUT_MS = 30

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

# ------------------------------------------------------------
# YouTube Description
# ------------------------------------------------------------
# YOUTUBE.txt im Ausgabeordner wird so zusammengesetzt:
#
#     BEFORE_TIMESTAMPS
#     <Inhalt von shorts.txt>      (der Timestamps-Teil)
#     AFTER_TIMESTAMPS
#
# Leere Texte werden übersprungen. Zwischen den Teilen steht
# jeweils eine Leerzeile.
#
# In allen drei Teilen wird BEATNAME durch den Namen des Beats
# ersetzt (aus dem Dateinamen).
#
# Ein Text steht zwischen den dreifachen Anführungszeichen und darf
# mehrere Zeilen haben. Beispiel:
#
# BEFORE_TIMESTAMPS = """
# BEATNAME | Free Type Beat
# Kostenlos nutzen mit Credit: prod. by DEINNAME
# """
# ------------------------------------------------------------

BEFORE_TIMESTAMPS = """
Example text before timestamps
yea
"""

AFTER_TIMESTAMPS = """
Example text after timestamps
"""