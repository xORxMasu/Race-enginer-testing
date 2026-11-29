"""Small, conservative offline lap statistics for iRacing telemetry.

This deliberately does NOT infer understeer or oversteer from a few scalar signals.
"""
import math
from collections import deque
from lap_time import format_lap_time


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


class LapAnalyzer:
    def __init__(self):
        self.identity = None
        self.current_lap = None
        self.samples = []
        self.recent = deque(maxlen=8)
        self.completed = 0

    def reset(self):
        self.current_lap = None
        self.samples = []

    def sample(self, car, track, vals):
        """Returns a completed valid lap summary, or None.

        A complete lap needs a *start* transition and a subsequent finish
        transition. Rejects out-laps, pit laps, missing timings and short data.
        """
        ident = (str(car), str(track), vals.get("SessionNum"))
        if ident != self.identity:
            self.identity = ident
            self.reset()
            self.recent.clear()

        lap = number(vals.get("Lap"))
        if lap is None or lap < 0:
            return None
        lap = int(lap)
        on_track = vals.get("IsOnTrack") is True
        in_pits = vals.get("OnPitRoad") is True

        if self.current_lap is None:
            self.current_lap = lap
            return None

        if lap != self.current_lap:
            old = self.samples
            old_lap = self.current_lap
            self.current_lap = lap
            self.samples = []
            if lap != old_lap + 1 or len(old) < 40 or any(s["pit"] for s in old):
                return None
            seconds = number(vals.get("LapLastLapTime"))
            if seconds is None or not (25 <= seconds <= 1800):
                return None
            speeds = [s["speed"] for s in old if s["speed"] is not None]
            if not speeds:
                return None
            brakes = [s["brake"] for s in old if s["brake"] is not None]
            overlap = sum(1 for s in old if s["brake"] is not None
                          and s["throttle"] is not None
                          and s["brake"] > 0.12 and s["throttle"] > 0.12)
            lateral = [abs(s["lat"]) for s in old if s["lat"] is not None]
            report = {
                "lap": old_lap,
                "time": round(seconds, 3),
                "avg_speed_kmh": round(sum(speeds) / len(speeds) * 3.6, 1),
                "max_speed_kmh": round(max(speeds) * 3.6, 1),
                "max_lateral_ms2": round(max(lateral), 2) if lateral else None,
                "hard_brake_pct": round(100 * sum(b > 0.65 for b in brakes) / len(brakes), 1) if brakes else None,
                "pedal_overlap_pct": round(100 * overlap / len(old), 1),
                "samples": len(old),
            }
            self.recent.append(report)
            self.completed += 1
            return report

        if not on_track or in_pits:
            self.samples.append({"pit": True})
            return None
        self.samples.append({
            "pit": False,
            "speed": number(vals.get("Speed")),
            "brake": number(vals.get("Brake")),
            "throttle": number(vals.get("Throttle")),
            "lat": number(vals.get("LatAccel")),
        })
        return None

    def summary(self):
        if not self.recent:
            return "No complete clean laps analyzed yet. Drive two full laps to establish a baseline."
        laps = list(self.recent)
        fastest = min(s["time"] for s in laps)
        avg = sum(s["time"] for s in laps) / len(laps)
        newest = laps[-1]
        lines = [
            f"Clean laps analyzed: {len(laps)} (most recent 8)",
            f"Latest: lap {newest['lap']} | {format_lap_time(newest['time'])}",
            f"Best: {format_lap_time(fastest)} | Mean: {format_lap_time(avg)}",
            f"Latest avg / max speed: {newest['avg_speed_kmh']:.1f} / {newest['max_speed_kmh']:.1f} km/h",
            f"Latest brake+throttle overlap: {newest['pedal_overlap_pct']:.1f}% of samples",
        ]
        if len(laps) >= 3:
            variance = sum((lap["time"] - avg)**2 for lap in laps) / len(laps)
            lines.append(f"Lap consistency (standard deviation): {math.sqrt(variance):.2f}s")
        if newest["max_lateral_ms2"] is not None:
            lines.append(f"Peak lateral acceleration: {newest['max_lateral_ms2']:.2f} m/s²")
        lines.append("Analysis is observational; it cannot identify balance faults reliably yet.")
        return "\n".join(lines)

    def notes(self):
        if len(self.recent) < 2:
            return "Complete at least two clean laps for data-guided observations."
        newest = self.recent[-1]
        notes = []
        if newest["pedal_overlap_pct"] >= 5:
            notes.append(
                "Brake and throttle overlap occurs in multiple samples. "
                "Review whether this is intentional technique before changing the setup."
            )
        if len(self.recent) >= 3:
            times = [s["time"] for s in self.recent]
            avg = sum(times) / len(times)
            spread = (sum((t - avg)**2 for t in times) / len(times)) ** 0.5
            if spread > 1.5:
                notes.append(
                    "Lap times vary substantially. Improve consistency before evaluating "
                    "small suspension adjustments."
                )
        if not notes:
            notes.append(
                "No strong automatic warning from these basic signals. Choose a handling "
                "symptom below for a cautious adjustment to test."
            )
        return "\n\n".join(notes)
