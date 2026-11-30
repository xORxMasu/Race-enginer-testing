"""Measured setup experiment results; no fabricated performance gains."""
import math


def _times(laps):
    return [
        float(lap["time"]) for lap in laps
        if isinstance(lap, dict)
        and isinstance(lap.get("time"), (float, int))
        and not isinstance(lap.get("time"), bool)
        and math.isfinite(lap["time"]) and lap["time"] > 0
    ]


def results_report(before, after, changes=(), mode="Build Setup", note=""):
    old = _times(before)
    new = _times(after)
    lines = [
        "SETUP ENGINEER  /  RESULTS",
        "",
        f"Mode: {mode}",
        "Compare only complete, validated clean laps from the same session.",
        "",
        "CHANGE DETECTED IN IRACING GARAGE",
    ]
    if changes:
        for name, current, changed in changes[:8]:
            lines.append(f"  {name}: {current}  →  {changed}")
    else:
        lines.append("  No garage change recorded yet.")
    lines.extend(["", "BEFORE CHANGE"])
    if old:
        lines.extend([
            f"  Clean laps: {len(old)}",
            f"  Best: {min(old):.3f}s",
            f"  Average: {sum(old) / len(old):.3f}s",
        ])
    else:
        lines.append("  No valid baseline laps saved before this change.")
    lines.extend(["", "AFTER CHANGE"])
    if new:
        lines.extend([
            f"  Clean laps: {len(new)}",
            f"  Best: {min(new):.3f}s",
            f"  Average: {sum(new) / len(new):.3f}s",
        ])
    else:
        lines.append("  No valid comparison laps completed yet.")
    if len(old) >= 2 and len(new) >= 2:
        delta = sum(new) / len(new) - sum(old) / len(old)
        lines.extend([
            "",
            "MEASURED LAP-TIME COMPARISON",
            f"  After - before average: {delta:+.3f}s",
            "  " + ("Faster on average in this sample." if delta < -0.001
                    else "Slower on average in this sample." if delta > 0.001
                    else "No meaningful difference in measured average."),
            "",
            "  Don't keep/revert on this number alone. Check lap conditions,",
            "  fuel load, tires, weather, traffic and repeatability.",
        ])
    else:
        lines.extend([
            "",
            "INSUFFICIENT EVIDENCE",
            "  Collect at least two valid clean laps before and after each",
            "  individual setup change to compare measured performance.",
        ])
    if note:
        lines.extend(["", "PLAN STATUS", note])
    lines.extend([
        "",
        "The app does not change iRacing garage settings automatically.",
        "Decide whether to keep or revert the adjustment in iRacing.",
    ])
    return "\n".join(lines)
