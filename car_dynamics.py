"""Conservative car-dynamics observations from live iRacing SDK channels.

Observe measured dynamics; do not claim shock travel = remaining suspension
travel, wheel speed = true tire slip, or steering input = a mechanical fault.
No automatic changes to garage settings.
"""
import math
from collections import deque

WHEELS = ("LF", "RF", "LR", "RR")
OPTIONAL_CHANNELS = tuple(
    f"{wheel}{suffix}" for wheel in WHEELS
    for suffix in ("shockDefl", "shockVel", "rideHeight", "speed")
) + ("VertAccel", "Roll", "Pitch", "RollRate", "PitchRate")
BASE_CHANNELS = ("Speed", "Throttle", "Brake", "LatAccel", "LongAccel", "YawRate", "LapDistPct",
                 "OnPitRoad", "IsOnTrack", "SessionNum")


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def percentile(values, fraction):
    """No extrapolation: observed p95 rather than a physical mechanical limit."""
    values = sorted(x for x in values if x is not None)
    if not values:
        return None
    return values[min(len(values) - 1, int((len(values) - 1) * fraction))]


class DynamicsAnalyzer:
    def __init__(self, max_samples=2400):
        self.identity = None
        self.samples = deque(maxlen=max_samples)
        self.available = set()
        self.last_note = "Connect to iRacing and collect on-track dynamics data."

    def reset(self, keep_identity=True):
        self.samples.clear()
        if not keep_identity:
            self.identity = None
            self.available.clear()
        self.last_note = "Collect another clean on-track run to evaluate car behavior."

    def sample(self, car, track, values, available=None):
        identity = (str(car), str(track), values.get("SessionNum"))
        if identity != self.identity:
            self.identity = identity
            self.reset()
        if available is not None:
            self.available = set(available)
        if values.get("IsOnTrack") is not True or values.get("OnPitRoad") is True:
            return False
        speed = number(values.get("Speed"))
        if speed is None or speed < 5:
            return False
        snapshot = {key: number(values.get(key)) if (available is None or key in self.available) else None
                    for key in OPTIONAL_CHANNELS}
        snapshot.update({key: number(values.get(key)) for key in (
            "Speed", "Throttle", "Brake", "LatAccel", "LongAccel", "YawRate",
        )})
        self.samples.append(snapshot)
        return True

    def observations(self):
        samples = list(self.samples)
        count = len(samples)
        results = []
        if count < 80:
            return results, f"Collect more on-track data ({count}/80 usable samples)."
        for wheel in WHEELS:
            deflections = [s[f"{wheel}shockDefl"] for s in samples
                           if s[f"{wheel}shockDefl"] is not None]
            velocities = [abs(s[f"{wheel}shockVel"]) for s in samples
                          if s[f"{wheel}shockVel"] is not None]
            heights = [s[f"{wheel}rideHeight"] for s in samples
                       if s[f"{wheel}rideHeight"] is not None]
            if len(deflections) >= 60:
                results.append({
                    "category": "Suspension", "wheel": wheel, "metric": "shock deflection range",
                    "value": round((max(deflections) - min(deflections)) * 1000, 1),
                    "unit": "mm", "samples": len(deflections),
                    "note": "Observed displacement range, NOT available bump travel or bump-stop contact.",
                })
            if len(velocities) >= 60:
                results.append({
                    "category": "Suspension", "wheel": wheel, "metric": "p95 shock velocity",
                    "value": round(percentile(velocities, 0.95), 3),
                    "unit": "m/s", "samples": len(velocities),
                    "note": "Measured shock speed, not evidence alone of wrong damper settings.",
                })
            if len(heights) >= 60:
                results.append({
                    "category": "Chassis", "wheel": wheel, "metric": "lowest ride height",
                    "value": round(min(heights) * 1000, 1),
                    "unit": "mm", "samples": len(heights),
                    "note": "Lowest observed ride height; zero is not guaranteed to mean bottoming.",
                })
        # Limit wheel-speed comparison to near-straight acceleration. Corner
        # geometry otherwise changes relative speed independently of traction.
        straight = [
            s for s in samples
            if s["Speed"] is not None and s["Speed"] > 12
            and s["Throttle"] is not None and s["Throttle"] > 0.65
            and s["Brake"] is not None and s["Brake"] < 0.05
            and s["LatAccel"] is not None and abs(s["LatAccel"]) < 1.8
            and s["YawRate"] is not None and abs(s["YawRate"]) < 0.12
        ]
        for wheel in WHEELS:
            slip = [(s[f"{wheel}speed"] - s["Speed"]) / s["Speed"] * 100
                    for s in straight if s[f"{wheel}speed"] is not None
                    and 0 <= s[f"{wheel}speed"] < 140]
            if len(slip) >= 25:
                results.append({
                    "category": "Traction", "wheel": wheel,
                    "metric": "p95 straight-line wheel-speed difference",
                    "value": round(percentile(slip, 0.95), 1),
                    "unit": "%", "samples": len(slip),
                    "note": "Wheel/chassis speed difference is a proxy; tire radius and calibration matter.",
                })
        for name, key in (("lateral", "LatAccel"), ("longitudinal", "LongAccel"),
                          ("vertical", "VertAccel")):
            accels = [abs(s[key]) / 9.80665 for s in samples if s.get(key) is not None]
            if len(accels) >= 60:
                results.append({
                    "category": "G forces", "wheel": None, "metric": f"p95 {name} load",
                    "value": round(percentile(accels, 0.95), 2),
                    "unit": "g", "samples": len(accels),
                    "note": "Observed acceleration, not a standalone setup diagnosis.",
                })
        return results, "Measured samples are observational; no mechanical limits are inferred."

    def report(self, mode="Build Setup"):
        findings, note = self.observations()
        lines = [
            "CAR DYNAMICS — LIVE TELEMETRY EVIDENCE",
            f"Mode: {mode}",
            f"Usable on-track samples: {len(self.samples)}",
            "",
            "WHAT THE CAR IS ACTUALLY DOING",
        ]
        if not findings:
            lines.append(note)
        for category in ("Suspension", "Chassis", "Traction", "G forces"):
            subset = [x for x in findings if x["category"] == category]
            if not subset:
                continue
            lines.extend(["", category.upper()])
            for item in subset:
                prefix = (item["wheel"] + " ") if item["wheel"] else ""
                lines.append(f"{prefix}{item['metric']}: {item['value']} {item['unit']}"
                             f" ({item['samples']} samples)")
        lines.extend([
            "", "INTERPRETATION / LIMITS",
            "High shock velocity, large deflection, or wheel-speed mismatch",
            "Shock deflection range is NOT available bump travel or proof of bottoming.",
            "These values can flag areas to investigate, but cannot prove bottoming,",
            "wheelspin, handling balance or an incorrect garage setting.",
            "Wheel/chassis speed difference is a proxy, not measured tire slip.",
            "A larger adjustment is only an experiment when the car's legal",
            "garage increments, range and direction are verified.",
            "Use repeated matched laps to determine whether a change helped.",
        ])
        if self.available:
            missing = [k for k in OPTIONAL_CHANNELS if k not in self.available]
            if missing:
                lines.extend(["", "SDK channels unavailable for this car/session:",
                              ", ".join(missing)])
        return "\n".join(lines)
