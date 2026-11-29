"""Conservative driving-focused feedback from actual completed iRacing laps.

This module never claims to identify a specific braking point, racing line,
understeer or mechanical fault from aggregate telemetry alone.
"""
import math
from lap_time import format_lap_time


def _valid(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def driver_report(laps, sector_laps=None, corner_findings=None, car=None, track=None):
    laps = [lap for lap in list(laps or [])[-8:]
            if isinstance(lap, dict) and _valid(lap.get("time"))
            and 25 <= lap["time"] <= 1800]
    sector_laps = list(sector_laps or [])
    corner_findings = list(corner_findings or [])
    lines = [
        "DRIVER ANALYSIS — TELEMETRY-BASED COACHING",
        "Car: " + str(car or "Waiting for iRacing"),
        "Track: " + str(track or "Waiting for iRacing"),
        "",
        "This report uses only completed, validated laps. No fabricated track markers.",
        "",
    ]
    if not laps:
        return "\n".join(lines + [
            "No clean, complete lap data yet.",
            "Drive at least two clean laps to see consistency and pedal observations.",
            "Sector observations require the track's iRacing SDK sector definitions.",
        ])
    times = [float(x["time"]) for x in laps]
    mean = sum(times) / len(times)
    fastest = min(times)
    latest = laps[-1]
    lines.extend([
        "LAP PERFORMANCE",
        f"Clean laps: {len(laps)} (last 8)",
        f"Best: {format_lap_time(fastest)}",
        f"Latest: {format_lap_time(latest['time'])} ({latest['time'] - fastest:+.3f}s vs best)",
        f"Mean: {format_lap_time(mean)}",
    ])
    if len(laps) >= 2:
        std = math.sqrt(sum((t - mean) ** 2 for t in times) / len(times))
        lines.append(f"Lap time spread (std. deviation): {std:.3f}s")
        if std >= 1.5:
            lines.append("FOCUS: Repeatability — large lap-time variation; aim for consistent braking and exits first.")
        elif std <= 0.5:
            lines.append("OBSERVATION: Lap times are tightly grouped. Review specific sectors next.")
        else:
            lines.append("FOCUS: Compare the largest lap-time losses before changing your driving.")
    else:
        lines.append("Drive another clean lap to measure repeatability.")
    lines.extend(["", "PEDAL HABITS"])
    overlaps = [float(x["pedal_overlap_pct"]) for x in laps if _valid(x.get("pedal_overlap_pct"))]
    if overlaps:
        latest_overlap = float(latest["pedal_overlap_pct"]) if _valid(latest.get("pedal_overlap_pct")) else overlaps[-1]
        average_overlap = sum(overlaps) / len(overlaps)
        lines.append(f"Latest brake/throttle overlap: {latest_overlap:.1f}% of samples")
        lines.append(f"Average overlap: {average_overlap:.1f}% of samples")
        if len(overlaps) >= 2 and average_overlap >= 5:
            lines.append("REVIEW: Overlap is present frequently. Check whether this is intentional technique, not automatically a driving error.")
        else:
            lines.append("Overlap alone does not establish a driving error.")
    else:
        lines.append("No reliable pedal overlap statistics available.")
    hard_brake = latest.get("hard_brake_pct")
    if _valid(hard_brake):
        lines.append(f"Latest samples above 65% brake: {hard_brake:.1f}%")
        lines.append("This is sample frequency, not a braking-distance or lock-up measurement.")
    lines.extend(["", "SECTOR PRIORITY"])
    valid_sectors = [
        s for s in sector_laps
        if isinstance(s, dict) and _valid(s.get("time"))
        and isinstance(s.get("sector_times"), list)
        and s.get("sector_starts")
    ]
    if len(valid_sectors) >= 2:
        last = valid_sectors[-1]
        candidates = [s for s in valid_sectors[:-1]
                      if s.get("sector_starts") == last.get("sector_starts")
                      and len(s.get("sector_times", [])) == len(last["sector_times"])]
        if candidates:
            reference = min(candidates, key=lambda item: item["time"])
            diffs = [
                a - b for a, b in zip(last["sector_times"], reference["sector_times"])
                if _valid(a) and _valid(b)
            ]
            if len(diffs) == len(last["sector_times"]) and diffs:
                worst = max(range(len(diffs)), key=diffs.__getitem__)
                for i, diff in enumerate(diffs, 1):
                    lines.append(f"Sector {i}: {diff:+.3f}s vs reference lap")
                if diffs[worst] > 0.15:
                    lines.append(f"FOCUS: Sector {worst + 1} is the largest loss ({diffs[worst]:+.3f}s). Compare braking, steering and throttle traces there.")
                else:
                    lines.append("No measured sector loss exceeds 0.15 seconds.")
                lines.append("Sector boundaries are SDK-provided; durations are interpolated estimates.")
            else:
                lines.append("Sector values incomplete; no reliable sector comparison.")
        else:
            lines.append("Sector definitions changed or comparison laps unavailable.")
    else:
        lines.append("Drive two clean laps with official iRacing sector definitions to compare sectors.")
    lines.extend(["", "CORNER OBSERVATIONS"])
    if corner_findings:
        for finding in corner_findings[:5]:
            pct = finding.get("pct")
            desc = str(finding.get("signal") or "Repeatable steering activity")
            where = f"at about {pct:.1f}% of lap" if _valid(pct) else "at an approximate corner"
            votes = finding.get("votes")
            observed = finding.get("laps")
            lines.append(f"• {desc} {where} ({votes}/{observed} clean laps)")
        lines.append("Consider smooth control inputs first. Steering correction is not proof of oversteer or setup fault.")
    else:
        lines.append("No repeatable corner behavior flagged yet; gather consistent clean laps.")
    lines.extend([
        "", "COACHING LIMITS",
        "No automatic assessment of racing line, exact braking point or driver skill rating.",
        "Compare like-for-like laps with similar tires, fuel and track conditions.",
    ])
    return "\n".join(lines)
