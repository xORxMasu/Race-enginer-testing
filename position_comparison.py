"""Compare iRacing sectors using SDK SplitTimeInfo boundaries.

Timing is finalized after the SDK has had a moment to publish the just-completed
lap. A misaligned last-lap time is rejected rather than attributed to a wrong lap.
"""
import math
from collections import deque
from lap_time import format_lap_time


def valid(v):
    return isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v)


def extract_sectors(split_info):
    """Use actual sector starts supplied by the track, not invented 25% splits."""
    if not isinstance(split_info, dict):
        return []
    items = split_info.get("Sectors")
    if not isinstance(items, list):
        return []
    starts = []
    for item in items:
        if not isinstance(item, dict):
            return []
        x = item.get("SectorStartPct")
        if valid(x) and 0 <= x < 1:
            starts.append(float(x))
    starts = sorted(set(starts))
    if not starts or starts[0] > 0.015 or len(starts) < 2:
        return []
    starts[0] = 0.0
    return starts + [1.0]


def crossing(samples, at):
    for a, b in zip(samples, samples[1:]):
        if a[0] <= at <= b[0] and b[0] > a[0]:
            return a[1] + (at - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
    return None


class PositionComparison:
    def __init__(self):
        self.identity = None
        self.lap = None
        self.samples = []
        self.pending = None
        self.laps = deque(maxlen=8)
        self.last_note = "Waiting for iRacing sector definitions."

    def reset(self):
        self.lap = None
        self.samples = []
        self.pending = None

    def finalize(self, vals):
        if self.pending is None:
            return None
        p = self.pending
        clock = vals.get("SessionTime")
        if not valid(clock) or clock - p["crossed_at"] < 1.0:
            return None
        self.pending = None
        seconds = vals.get("LapLastLapTime")
        observed = p["observed"]
        if not valid(seconds) or not 25 <= seconds <= 1800:
            self.last_note = "Last-lap time unavailable; sector comparison skipped."
            return None
        # Detect the known stale-SDK-last-lap issue before associating a lap time.
        if abs(seconds - observed) > max(1.25, 0.018 * seconds):
            self.last_note = (
                "SDK timing doesn't agree with measured lap clock; "
                "sector comparison skipped to avoid showing the wrong lap."
            )
            return None
        elapsed = [0.0] + [
            (x - p["first_clock"]) / observed * seconds for x in p["crossings"]
        ] + [seconds]
        segments = [round(elapsed[i + 1] - elapsed[i], 3) for i in range(len(elapsed) - 1)]
        if any(x <= 0 for x in segments):
            return None
        report = {
            "lap": p["lap"],
            "time": round(seconds, 3),
            "sector_times": segments,
            "sector_starts": p["starts"],
            "approximate": True,
        }
        self.laps.append(report)
        self.last_note = ""
        return report

    def sample(self, car, track, vals, split_info=None):
        starts = extract_sectors(split_info)
        identity = (car, track, vals.get("SessionNum"), tuple(starts))
        if identity != self.identity:
            self.identity = identity
            self.laps.clear()
            self.reset()
            self.last_note = (
                "Official sector definitions unavailable from SDK."
                if not starts else "Waiting for two full laps."
            )
        # On the new lap, finalize the previous lap only after a short delay.
        finished = self.finalize(vals)
        lap = vals.get("Lap")
        if not valid(lap) or lap < 0:
            return finished
        lap = int(lap)
        clock = vals.get("SessionTime")
        if not valid(clock):
            return finished
        if self.lap is None:
            self.lap = lap
            return finished
        if lap != self.lap:
            old = self.samples
            old_lap = self.lap
            self.lap = lap
            self.samples = []
            if not starts or lap != old_lap + 1 or len(old) < 40:
                return finished
            if any(x[2] for x in old):
                self.last_note = "Pit/off-track lap excluded."
                return finished
            if old[0][0] > 0.025 or old[-1][0] < 0.97:
                self.last_note = "Incomplete distance trace; skipped."
                return finished
            if any(b[0] < a[0] for a, b in zip(old, old[1:])):
                self.last_note = "Out-of-order track positions; skipped."
                return finished
            observed = clock - old[0][1]
            if observed < 25 or observed > 1800:
                return finished
            crossings = [crossing(old, x) for x in starts[1:-1]]
            if any(x is None for x in crossings):
                self.last_note = "Sector crossing unavailable; skipped."
                return finished
            self.pending = {
                "lap": old_lap,
                "first_clock": old[0][1],
                "crossings": crossings,
                "crossed_at": clock,
                "observed": observed,
                "starts": starts,
            }
            return finished
        pct = vals.get("LapDistPct")
        if valid(pct) and 0 <= pct <= 1:
            self.samples.append((
                float(pct), float(clock),
                vals.get("OnPitRoad") is True or vals.get("IsOnTrack") is not True,
            ))
        return finished

    def report(self):
        if not self.laps:
            return "SECTOR COMPARISON\n" + self.last_note
        if len(self.laps) < 2:
            item = self.laps[-1]
            return (
                f"Recorded lap {item['lap']}: {format_lap_time(item['time'])}\n"
                "Drive another complete lap for sector comparison."
            )
        latest = self.laps[-1]
        best = min(list(self.laps)[:-1], key=lambda x: x["time"])
        if latest["sector_starts"] != best["sector_starts"]:
            return "Sector definitions changed; reference comparison unavailable."
        lines = [
            "OFFICIAL TRACK SECTORS (SDK-defined boundaries)",
            f"Latest lap {latest['lap']}: {format_lap_time(latest['time'])}",
            f"Reference lap {best['lap']}: {format_lap_time(best['time'])}",
        ]
        gaps = [
            round(a - b, 3)
            for a, b in zip(latest["sector_times"], best["sector_times"])
        ]
        for i, gap in enumerate(gaps):
            lines.append(
                f"Sector {i + 1}: {format_lap_time(latest['sector_times'][i])}"
                f"  |  delta {gap:+.3f}s"
            )
        worst = max(range(len(gaps)), key=lambda i: gaps[i])
        if gaps[worst] > 0.15:
            lines.append(f"Biggest loss: Sector {worst + 1} ({gaps[worst]:+.3f}s).")
        else:
            lines.append("No sector lost more than 0.15s.")
        lines.append(
            "Sector durations are estimated by interpolating recorded session time "
            "at iRacing's sector boundaries. Validate against the iRacing timing screen."
        )
        lines.append(
            "A slower sector alone does not identify driver error or car setup."
        )
        return "\n".join(lines)
