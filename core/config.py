### DEFAULT SETTINGS
import os

# Ordner, in dem alle Skript-Dateien liegen
# z.B. shorts.txt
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
# Short Video Crop
# ------------------------------------------------------------
# Steuert die horizontale Position des 9:16 Ausschnitts.
#
#  0.0 = Mitte
# -1.0 = ganz links
# +1.0 = ganz rechts
#
# Beispiel: SHORT_CROP_POSITION = 0.2
# verschiebt den sichtbaren Bereich nach rechts.
# ------------------------------------------------------------

SHORT_CROP_POSITION = 0.0

