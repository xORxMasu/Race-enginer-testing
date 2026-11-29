"""Display iRacing lap durations in standard racing notation."""
import math


def format_lap_time(seconds):
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return "—"
    if not math.isfinite(seconds) or seconds <= 0:
        return "—"
    total_millis = int(round(seconds * 1000))
    minutes, remainder = divmod(total_millis, 60000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{minutes}:{whole_seconds:02d}.{millis:03d}"
