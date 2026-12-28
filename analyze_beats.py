"""Estimate BPM and key for several beats at once.

Start with:  python analyze_beats.py
Options:     python analyze_beats.py --help
"""

import sys

from core.analyze_beats import main

if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nCancelled with Ctrl+C.")
