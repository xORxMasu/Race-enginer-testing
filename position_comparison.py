"""Track-position-based comparison of completed laps.

Uses four equal distance ranges, not named corners. Findings are observations,
not a determination that a car setup or driver caused the time difference.
"""
import math
from collections import deque

from lap_time import format_lap_time


def finite(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def crossing(samples, fraction):
    """Linear interpolation of SDK session clock at track fraction."""
    for a, b in zip(samples, samples[1:]):
        if a[0] <= fraction <= b[0] and b[0] > a[0]:
            return a[1] + (fraction - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
    return None


class PositionComparison:
    def __init__(self):
        self.identity = None
        self.lap = None
        self.samples = []
        self.laps = deque(maxlen=8)
        self.last_note = ""

    def reset(self):
        self.lap = None
        self.samples = []

    def sample(self, car, track, vals):
        identity = (car, track, vals.get("SessionNum"))
        if identity != self.identity:
            self.identity = identity
            self.laps.clear()
            self.reset()
            self.last_note = ""
        lap = vals.get("Lap")
        if not finite(lap) or lap < 0:
            return None
        lap = int(lap)
        if self.lap is None:
            self.lap = lap
            return None
        if lap != self.lap:
            previous = self.samples
            old_lap = self.lap
            self.lap = lap
            self.samples = []
            # First observed lap may begin midlap. The coverage check rejects it.
            if lap != old_lap + 1 or len(previous) < 40:
                return None
            if any(x[4] for x in previous):
                return None
            # Boundary transition may contain a 0-1 fraction for the new lap.
            # Do not use it as the old lap's closing sample.
            if previous[0][0] > 0.02 or previous[-1][0] < 0.96:
                self.last_note = "A complete distance trace was not available; comparison skipped."
                return None
            if any(b[0] < a[0] for a, b in zip(previous, previous[1:])):
                self.last_note = "Non-monotonic track position; comparison skipped."
                return None
            # SDK last-lap time is the authoritative full-lap duration.
            duration = vals.get("LapLastLapTime")
            if not finite(duration) or not (25 <= duration <= 1800):
                return None
            # Need credible session clock and realistic cumulative duration.
            time_values = [x[1] for x in previous]
            if any(not finite(t) for t in time_values):
                return None
            # The start / finish fraction are close but not identical to 0 and 1.
            # Interpolate internal split crossings and anchor the endpoints to the
            # authoritative lap time. Reject if recorded split clocks are invalid.
            splits = [crossing(previous, x) for x in (0.25, 0.5, 0.75)]
            if any(t is None for t in splits):
                return None
            observed = previous[-1][1] - previous[0][1]
            if observed <= 0 or abs(observed - duration) > max(5.0, duration * 0.10):
                self.last_note = "Lap clock and distance trace disagree; comparison skipped."
                return None
            # Interpolate elapsed positions using available observed trace bounds,
            # then proportionally scale to SDK's precise full-lap timing.
            elapsed = [0.0] + [(t - previous[0][1]) / observed * duration for t in splits] + [duration]
            quarters = [round(elapsed[i + 1] - elapsed[i], 3) for i in range(4)]
            if any(x <= 0 for x in quarters):
                return None
            sector_details = []
            for i in range(4):
                part = [x for x in previous if i / 4 <= x[0] < (i + 1) / 4]
                speeds = [x[2] for x in part if finite(x[2])]
                brakes = [x[3] for x in part if finite(x[3])]
                sector_details.append({
                    "mean_speed_kmh": round(sum(speeds) / len(speeds) * 3.6, 1) if speeds else None,
                    "braking_pct": round(sum(b > 0.2 for b in brakes) * 100 / len(brakes), 1) if brakes else None,
                })
            report = {
                "lap": old_lap,
                "time": round(duration, 3),
                "quarter_times": quarters,
                "quarter_details": sector_details,
            }
            self.laps.append(report)
            self.last_note = ""
            return report

        position = vals.get("LapDistPct")
        session_time = vals.get("SessionTime")
        if finite(position) and 0 <= position <= 1 and finite(session_time):
            self.samples.append((
                float(position), float(session_time),
                vals.get("Speed"), vals.get("Brake"),
                vals.get("OnPitRoad") is True or vals.get("IsOnTrack") is not True,
            ))
        return None

    def report(self):
        if len(self.laps) < 2:
            return ("Distance comparison: awaiting two fully observed clean laps. "
                    + (self.last_note or ""))
        fastest = min(self.laps, key=lambda item: item["time"])
        current = self.laps[-1]
        if fastest is current:
            comparison = list(self.laps)[-2]
            title = "Latest lap versus previous lap"
        else:
            comparison = fastest
            title = "Latest lap versus best recorded lap"
        gaps = [round(a - b, 3) for a, b in zip(current["quarter_times"], comparison["quarter_times"])]
        lines = [
            title,
            f"Latest: {format_lap_time(current['time'])}  |  Reference: {format_lap_time(comparison['time'])}",
            "Comparisons are in four equal track-distance ranges (not official sectors).",
        ]
        for i, gap in enumerate(gaps):
            s = current["quarter_details"][i]
            extra = (f" | avg {s['mean_speed_kmh']:.1f} km/h"
                     if s["mean_speed_kmh"] is not None else "")
            lines.append(f"  {i * 25}-{(i + 1) * 25}%: {gap:+.3f}s{extra}")
        worst = max(range(4), key=lambda i: gaps[i])
        if gaps[worst] > 0.15:
            lines.append(
                f"Most time lost: {worst * 25}-{(worst + 1) * 25}% of lap. "
                "Compare braking and corner exit technique in this distance range."
            )
        else:
            lines.append("No distance range stands out as a major time loss.")
        lines.append(
            "Caution: split gaps are approximate. This is NOT enough to diagnose "
            "understeer/oversteer or determine setup versus driver error."
        )
        return "\n".join(lines)
