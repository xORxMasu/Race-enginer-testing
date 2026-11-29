"""Offline iRacing track guide built only from SDK track metadata and validated telemetry.

No fabricated maps, turn names, braking markers or corner numbers. Sector
boundaries come from SplitTimeInfo; corner observations are approximate lap
distance percentages from clean-lap telemetry.
"""
import math
from position_comparison import extract_sectors


def valid(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def clean_text(value):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return None
    string = str(value).strip()
    return string if string else None


def guide_data(weekend=None, split_info=None, sector_laps=None, corners=None, live_pct=None):
    weekend = weekend if isinstance(weekend, dict) else {}
    sector_laps = list(sector_laps or [])
    corners = list(corners or [])
    name = clean_text(weekend.get("TrackDisplayName")) or clean_text(weekend.get("TrackName")) or "Waiting for iRacing"
    config = clean_text(weekend.get("TrackConfigName"))
    length = clean_text(weekend.get("TrackLength"))
    turns = weekend.get("TrackNumTurns")
    city = clean_text(weekend.get("TrackCity"))
    country = clean_text(weekend.get("TrackCountry"))
    location = ", ".join(p for p in (city, country) if p) or "Not provided by iRacing"
    starts = extract_sectors(split_info)
    sections = []
    if starts:
        # Boundaries are from the SDK, not guessed track quarters.
        for index, (start, end) in enumerate(zip(starts, starts[1:]), 1):
            sections.append({
                "number": index, "start_pct": round(start * 100, 2),
                "end_pct": round(end * 100, 2), "gap": None,
            })
    compatible = [
        lap for lap in sector_laps
        if isinstance(lap, dict)
        and lap.get("sector_starts") == starts
        and isinstance(lap.get("sector_times"), list)
        and len(lap["sector_times"]) == len(sections)
        and valid(lap.get("time"))
        and all(valid(v) and v > 0 for v in lap["sector_times"])
    ]
    if len(compatible) >= 2:
        reference = min(compatible[:-1], key=lambda x: x["time"])
        latest = compatible[-1]
        for item, current, previous in zip(sections, latest["sector_times"], reference["sector_times"]):
            item["gap"] = round(current - previous, 3)
    findings = []
    for f in corners[:8]:
        if not isinstance(f, dict) or not valid(f.get("pct")) or not 0 <= f["pct"] <= 100:
            continue
        finding = {
            "pct": round(f["pct"], 1),
            "signal": clean_text(f.get("signal")) or "Repeated steering activity",
            "votes": f.get("votes"),
            "laps": f.get("laps"),
        }
        findings.append(finding)
    pos = round(live_pct * 100, 1) if valid(live_pct) and 0 <= live_pct <= 1 else None
    return {
        "name": name, "configuration": config, "length": length,
        "turns": turns if isinstance(turns, int) and not isinstance(turns, bool) and turns >= 0 else None,
        "location": location, "sections": sections, "corners": findings,
        "live_pct": pos,
        "completed_sectors": len(compatible),
    }


def guide_report(data):
    lines = [
        "TRACK GUIDE  |  iRacing SDK + your clean laps",
        "",
        f"TRACK       {data['name']}",
    ]
    if data["configuration"]:
        lines.append(f"LAYOUT      {data['configuration']}")
    lines.append(f"LOCATION    {data['location']}")
    if data["length"]:
        lines.append(f"LENGTH      {data['length']}")
    if data["turns"] is not None:
        lines.append(f"TURNS       {data['turns']} (iRacing track metadata)")
    if data["live_pct"] is not None:
        lines.append(f"YOUR LAP POSITION   {data['live_pct']:.1f}%")
    lines.extend(["", "OFFICIAL SECTORS"])
    if not data["sections"]:
        lines.append("Official sector boundaries are not currently available.")
        lines.append("Connect to an iRacing session with SplitTimeInfo to view sector layout.")
    else:
        for section in data["sections"]:
            line = f"Sector {section['number']}   {section['start_pct']:.1f}% - {section['end_pct']:.1f}% of lap"
            if section["gap"] is not None:
                line += f"   latest vs reference: {section['gap']:+.3f}s"
            lines.append(line)
        if data["completed_sectors"] < 2:
            lines.append("Complete two validated laps to compare sector times.")
        else:
            losses = [s for s in data["sections"] if s["gap"] is not None]
            if losses:
                slowest = max(losses, key=lambda s: s["gap"])
                if slowest["gap"] > 0.15:
                    lines.append(f"STUDY SECTOR {slowest['number']}: largest measured loss, {slowest['gap']:+.3f}s.")
                else:
                    lines.append("No sector lost more than 0.15s against your reference lap.")
            lines.append("Sector times are interpolated estimates; cross-check iRacing timing.")
    lines.extend(["", "REPEATABLE CORNER OBSERVATIONS"])
    if not data["corners"]:
        lines.append("No repeatable corner traces yet. Drive multiple clean laps.")
    else:
        for event in data["corners"]:
            lines.append(f"Near {event['pct']:.1f}% lap: {event['signal']} ({event['votes']}/{event['laps']} laps)")
    lines.extend([
        "", "GUIDANCE",
        "Sector positions use iRacing SDK definitions; corner positions are approximate.",
        "This is not a surveyed track map. Turn names, racing lines and braking",
        "points require a verified track database or matched driving traces.",
        "Only review braking and throttle differences after collecting clean laps.",
    ])
    return "\n".join(lines)
