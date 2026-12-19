"""Zeit-Eingabe und -Formatierung (min:sek)."""


def parse_time(time_string):
    """Wandelt '0:42' oder '42' in Sekunden um."""
    parts = time_string.strip().split(":")

    if len(parts) == 2:
        minutes = float(parts[0])
        seconds = float(parts[1])

        if seconds >= 60:
            raise ValueError("Seconds must be below 60.")

        return minutes * 60 + seconds

    if len(parts) == 1:
        return float(parts[0])

    raise ValueError("Use min:second format, for example 0:42")


def format_time(seconds):
    """Wandelt Sekunden in 'm:ss.ss' um."""
    minutes = int(seconds // 60)
    remaining = seconds % 60

    return f"{minutes}:{remaining:05.2f}"