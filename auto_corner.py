"""Automatic, conservative corner-by-corner telemetry observations.

Only recognizes measurable corner events and repeatability; a steering correction
is not proof of oversteer, and speed loss is not proof of understeer.
No editable garage values are inferred from an SDK variable name.
"""
import math
from collections import deque


def num(x):
    return float(x) if isinstance(x, (float, int)) and not isinstance(x, bool) and math.isfinite(x) else None


class CornerAnalyzer:
    def __init__(self):
        self.identity = None
        self.lap = None
        self.samples = []
        self.recent = deque(maxlen=5)
        self.last_note = "Drive two complete clean laps to build corner evidence."

    def reset(self):
        self.lap = None
        self.samples = []

    def new_setup_baseline(self):
        """A changed garage setup must not be judged against pre-change laps."""
        self.recent.clear()
        self.reset()
        self.last_note = (
            "Garage setup changed. Drive two clean laps with this setup "
            "to build a new analysis baseline."
        )

    def sample(self, car, track, v):
        ident = (str(car), str(track), v.get("SessionNum"))
        if ident != self.identity:
            self.identity = ident
            self.recent.clear()
            self.reset()
        lap = num(v.get("Lap"))
        pct = num(v.get("LapDistPct"))
        t = num(v.get("SessionTime"))
        if lap is None or pct is None or t is None or not (0 <= pct <= 1):
            return False
        lap = int(lap)
        if self.lap is None:
            self.lap = lap
            return False
        if lap != self.lap:
            previous = self.samples
            old_lap = self.lap
            self.lap = lap
            self.samples = []
            if lap != old_lap + 1 or len(previous) < 120:
                return False
            if previous[0]["pct"] > 0.025 or previous[-1]["pct"] < 0.96:
                self.last_note = "Incomplete lap trace; skipped automatic corner analysis."
                return False
            if any(x["pit"] for x in previous):
                self.last_note = "Pit/off-track samples; skipped automatic corner analysis."
                return False
            recorded_incidents = [
                x["incidents"] for x in previous if x.get("incidents") is not None
            ]
            if recorded_incidents and (
                max(recorded_incidents) != min(recorded_incidents)
            ):
                self.last_note = "Incident count changed during lap; setup evidence rejected."
                return False
            if any(b["pct"] < a["pct"] for a, b in zip(previous, previous[1:])):
                return False
            corners = detect_corners(previous)
            if not corners:
                self.last_note = "No reliable corner events detected in this lap."
                return False
            self.recent.append({"lap": old_lap, "corners": corners})
            self.last_note = ""
            return True
        self.samples.append({
            "pct": pct, "t": t,
            "speed": num(v.get("Speed")),
            "steer": num(v.get("SteeringWheelAngle")),
            "yaw": num(v.get("YawRate")),
            "lat": num(v.get("LatAccel")),
            "throttle": num(v.get("Throttle")),
            "brake": num(v.get("Brake")),
            "pit": (
                v.get("OnPitRoad") is True
                or v.get("IsOnTrack") is not True
                or v.get("IsOnTrackCar") is False
                or v.get("PlayerTrackSurface") not in (None, 3)
            ),
            "incidents": num(v.get("PlayerCarMyIncidentCount")),
        })
        # Bound memory in case the sim is paused for hours.
        if len(self.samples) > 25000:
            self.samples = self.samples[-25000:]
        return False

    def findings(self):
        if not self.recent:
            return [], self.last_note
        # Buckets of 2.5% track distance let us compare recurring corner regions.
        groups = {}
        for lap in self.recent:
            seen = set()
            for c in lap["corners"]:
                key = round(c["center_pct"] * 40)
                if key in seen:
                    continue
                seen.add(key)
                groups.setdefault(key, []).append(c)
        findings = []
        for key, group in sorted(groups.items()):
            if len(group) < 2:
                continue
            for field, label, area, setting, action in (
                ("exit_corrections", "Repeated steering corrections on throttle",
                 "Rear", "Rear traction",
                 "Investigate rear traction and throttle technique. Review tires, "
                 "springs, dampers and roll balance, subject to actual garage availability."),
                ("entry_corrections", "Repeated steering corrections during braking",
                 "Drivetrain", "Braking stability",
                 "Review trail braking and downshifts. Confirm actual braking instability "
                 "with driver feedback before investigating available brake controls."),
                ("mid_corrections", "Repeated steering adjustments at steady mid-corner",
                 "Front", "Front grip",
                 "Check steering inputs and entry speed first. Examine tire grip and "
                 "front suspension evidence before considering any garage change; "
                 "steering corrections alone do not prove understeer."),
            ):
                votes = sum(1 for c in group if c[field] >= 2)
                if votes >= 2 and votes >= (len(group) + 1) // 2:
                    findings.append({
                        "pct": round(sum(c["center_pct"] for c in group) / len(group) * 100, 1),
                        "laps": len(group), "votes": votes,
                        "signal": label, "area": area, "setting": setting,
                        "action": action,
                        "confidence": "Moderate repeatability (not proof of handling cause)",
                    })
        findings.sort(key=lambda f: (-f["votes"], f["pct"]))
        if findings:
            return findings[:8], ""
        return [], (
            "Corner events recorded, but no repeatable actionable signal yet. "
            "Telemetry alone cannot reliably classify understeer versus oversteer."
        )

    def report(self):
        findings, note = self.findings()
        if not findings:
            return "AUTOMATIC CORNER ANALYSIS\n" + note
        lines = [
            "AUTOMATIC CORNER ANALYSIS",
            f"Clean laps with corner traces: {len(self.recent)}",
            "Track positions are approximate; no driving symptom selection needed.",
        ]
        for f in findings:
            lines.append(
                f"Near {f['pct']:.1f}% of lap: {f['signal']} "
                f"({f['votes']}/{f['laps']} observed laps)."
            )
        lines.append("These observations are not proof of a setup fault.")
        return "\n".join(lines)

    def plan(self):
        findings, note = self.findings()
        if not findings:
            return (
                "AUTOMATIC SETUP PLAN\n"
                + note + "\n\n"
                "No setup change recommended yet. Gather repeated clean laps "
                "and use consistent fuel, tires and conditions."
            )
        lines = [
            "AUTOMATIC SETUP PLAN — review after each run",
            "Telemetry suggests multiple areas to investigate, but applying all "
            "changes together would hide which one helped.",
            "",
        ]
        for i, f in enumerate(findings, 1):
            lines.extend([
                f"{i}. Near {f['pct']:.1f}% lap: {f['signal']}",
                f"   Confidence: {f['confidence']} ({f['votes']}/{f['laps']} laps)",
                f"   Garage: {f['area']} / {f['setting']} (availability unverified)",
                "   " + f["action"],
                "",
            ])
        lines.append(
            "TEST ORDER: Save baseline setup; make the first applicable change "
            "only; run 3-5 clean laps; compare sector times and consistency; "
            "keep or revert, then test the next item. Do not change settings "
            "while driving. No automatic garage writes."
        )
        return "\n".join(lines)


def detect_corners(samples):
    """Group sustained lateral-acceleration events, without claiming car balance."""
    runs = []
    active = []
    for s in samples:
        corner = (s["lat"] is not None and s["speed"] is not None
                  and s["speed"] > 9 and abs(s["lat"]) >= 2.3)
        if corner:
            active.append(s)
        elif active:
            runs.append(active)
            active = []
    if active:
        runs.append(active)
    result = []
    for points in runs:
        if len(points) < 8 or points[-1]["t"] - points[0]["t"] < 0.55:
            continue
        # A correction: steering reverses sharply over sequential samples,
        # with appreciable change in magnitude. This is NOT an oversteer label.
        entry = exit_ = mid_ = 0
        previous = None
        for index, p in enumerate(points):
            angle = p["steer"]
            if angle is None:
                continue
            if previous is not None and abs(angle - previous) >= 0.075:
                if (p["brake"] or 0) >= 0.12:
                    entry += 1
                if (p["throttle"] or 0) >= 0.45 and (p["brake"] or 0) < 0.1:
                    exit_ += 1
                if (0.25 <= index / len(points) <= 0.75 and
                        (p["brake"] or 0) < 0.1 and
                        0.08 <= (p["throttle"] or 0) < 0.45):
                    mid_ += 1
            previous = angle
        result.append({
            "center_pct": sum(p["pct"] for p in points) / len(points),
            "entry_corrections": entry,
            "exit_corrections": exit_,
            "mid_corrections": mid_,
            "max_lat": max(abs(p["lat"]) for p in points),
            "min_speed": min(p["speed"] for p in points),
        })
    return result
