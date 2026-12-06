"""Read-only analysis of Race Engineer's existing local SQLite telemetry.

This is a real-recorded-data review, not a reconstruction of an IBT session,
a proof of which .sto was used, or a car model with calibrated tire physics.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import sqlite3

from v8_garage_profiles import car_id
from gr86_phase_engine import analyze_phases, phase_report

MAX_DATABASE_BYTES = 350_000_000
MAX_ROWS = 200_000
CHANNELS = (
    "Speed", "SteeringWheelAngle", "YawRate", "LatAccel", "LongAccel",
    "Throttle", "Brake", "LFshockVel", "RFshockVel", "LRshockVel",
    "RRshockVel", "LFspeed", "RFspeed", "LRspeed", "RRspeed",
    "LFrideHeight", "RFrideHeight", "LRrideHeight", "RRrideHeight",
)
SHOCKS = ("LFshockVel", "RFshockVel", "LRshockVel", "RRshockVel")
WHEELS = ("LFspeed", "RFspeed", "LRspeed", "RRspeed")
HEIGHTS = ("LFrideHeight", "RFrideHeight", "LRrideHeight", "RRrideHeight")


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    return float(value) if math.isfinite(value) else None


def _mean(values):
    return sum(values)/len(values) if values else None


def _percentile(values, q=.95):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[round((len(ordered)-1)*q)]


def analyze_local_sqlite(filename, *, required_car="toyota_gr86"):
    """Analyze actual stored samples without copying them to the installed DB."""
    path = Path(filename)
    if not path.is_file() or not (0 < path.stat().st_size <= MAX_DATABASE_BYTES):
        raise ValueError("Select a nonempty Race Engineer SQLite database under 350 MB.")
    expected = car_id(required_car)
    if not expected:
        raise ValueError("Unsupported requested vehicle.")
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=2)
        connection.execute("PRAGMA query_only=ON")
        tables = {r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "samples" not in tables or "laps" not in tables:
            raise ValueError("Not a Race Engineer telemetry database (missing samples/laps).")
        total_rows = connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        if total_rows > MAX_ROWS:
            raise ValueError("This database needs a bounded export; too many sample records.")
        counters = defaultdict(int)
        channels = {name: 0 for name in CHANNELS}
        bins = defaultdict(list)
        lap_series = defaultdict(list)
        track_counts = defaultdict(int)
        phase_records = []
        for session, captured, payload in connection.execute(
                "SELECT session,captured,payload FROM samples ORDER BY captured"):
            try:
                item = json.loads(payload)
                if car_id(item.get("car")) != expected:
                    continue
                counters["matched_samples"] += 1
                telemetry = item.get("telemetry")
                if not isinstance(telemetry, dict):
                    continue
                phase_records.append((session, captured, item.get("track") or "Unknown", telemetry))
                for name in CHANNELS:
                    if _number(telemetry.get(name)) is not None:
                        channels[name] += 1
                if telemetry.get("IsOnTrack") is not True or telemetry.get("OnPitRoad") is True:
                    continue
                pct = _number(telemetry.get("LapDistPct"))
                speed = _number(telemetry.get("Speed"))
                if pct is None or not (0 <= pct <= 1) or speed is None or speed < 5:
                    continue
                track = str(item.get("track") or "Unknown")[:120]
                lap_no = telemetry.get("Lap")
                if isinstance(lap_no, bool) or not isinstance(lap_no, int):
                    continue
                counters["usable_on_track_samples"] += 1
                track_counts[track] += 1
                # Group in session + lap; a track percentage bin is NOT a
                # named corner and not a calibrated handling classification.
                key = (track, str(session), lap_no)
                lap_series[key].append(pct)
                sector = min(19, int(pct * 20))
                bins[(track, sector)].append(telemetry)
            except (json.JSONDecodeError, TypeError, ValueError):
                counters["skipped_malformed"] += 1
        lap_summaries = []
        if "laps" in tables:
            for lap_time, name, track, payload in connection.execute(
                    "SELECT captured,car,track,payload FROM laps"):
                if car_id(name) != expected:
                    continue
                try:
                    record = json.loads(payload)
                    if isinstance(record, dict):
                        lap_summaries.append({
                            "track": str(track)[:120], "lap": record.get("lap"),
                            "duration_seconds": record.get("time"),
                        })
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
    except sqlite3.DatabaseError as error:
        raise ValueError("Cannot safely read the SQLite telemetry: " + str(error)) from error
    finally:
        if connection is not None:
            connection.close()
    if not counters["matched_samples"] and not lap_summaries:
        raise ValueError("This database contains no supported GR86 telemetry.")
    phases = analyze_phases(phase_records)
    full_lap_groups = sum(
        1 for series in lap_series.values()
        if len(series) >= 100 and min(series) <= 0.08 and max(series) >= .92)
    sector_summaries = []
    for (track, sector), samples in bins.items():
        if len(samples) < 5:
            continue
        def ch(name, absolute=False):
            values = [_number(row.get(name)) for row in samples]
            return [abs(x) if absolute else x for x in values if x is not None]
        lateral = ch("LatAccel", absolute=True)
        speed = ch("Speed")
        braking = ch("Brake")
        throttle = ch("Throttle")
        steering = ch("SteeringWheelAngle", absolute=True)
        yaw = ch("YawRate", absolute=True)
        shocks = {name: _percentile(ch(name, absolute=True))
                  for name in SHOCKS}
        sector_summaries.append({
            "track": track,
            "range_pct": [sector*5, sector*5+5],
            "samples": len(samples),
            "speed_mean_mps": _mean(speed),
            "lateral_abs_mean_ms2": _mean(lateral),
            "steering_abs_mean_radians": _mean(steering),
            "yaw_abs_mean_radians_s": _mean(yaw),
            "braking_share": _mean([1 if x >= .25 else 0 for x in braking]),
            "throttle_share": _mean([1 if x >= .6 else 0 for x in throttle]),
            "shock_p95_abs_mps": shocks,
        })
    sector_summaries.sort(key=lambda x: (
        -(x["lateral_abs_mean_ms2"] or 0), -x["samples"]))
    return {
        "source": "Race Engineer local SQLite, real stored samples",
        "phase_evidence": phases,
        "car_id": expected, "all_database_rows": total_rows,
        "matched_samples": counters["matched_samples"],
        "usable_on_track_samples": counters["usable_on_track_samples"],
        "skipped_malformed": counters["skipped_malformed"],
        "lap_records": len(lap_summaries),
        "complete_lap_groups_in_samples_estimate": full_lap_groups,
        "tracks": dict(track_counts),
        "channel_non_null_counts": channels,
        "wheel_speeds_available": all(channels[x] > 0 for x in WHEELS),
        "ride_heights_available": all(channels[x] > 0 for x in HEIGHTS),
        "sector_observations": sector_summaries[:35],
        "warnings": [
            "Database recordings are not linked to a particular .sto or .htm setup.",
            "5% lap-position bins are not labeled track corners or calibrated understeer/oversteer.",
            "A lap summary is not proof that the matching sample stream is complete.",
            "No legal garage values, setup causation, tech pass or lap-time gains are inferred.",
        ],
    }


def readable_sqlite_report(result):
    lines = [
        "REAL GR86 SQLITE TELEMETRY — READ ONLY",
        "Recorded samples: " + str(result["matched_samples"]) +
        " | usable on-track: " + str(result["usable_on_track_samples"]),
        "Saved lap records: " + str(result["lap_records"]) +
        " | sampled full-lap groups (estimated): " +
        str(result["complete_lap_groups_in_samples_estimate"]),
        "Tracks represented: " + ", ".join(result["tracks"]) if result["tracks"] else
        "No usable on-track samples.",
        "Wheel speed: " + ("available" if result["wheel_speeds_available"] else "unavailable / partial"),
        "Ride height: " + ("available" if result["ride_heights_available"] else "unavailable / partial"),
        "", "HIGHEST OBSERVED LATERAL-LOAD POSITION BINS (not proven handling faults):",
    ]
    for sector in result["sector_observations"][:8]:
        lines.append(
            "  " + sector["track"] + " " +
            str(sector["range_pct"][0]) + "–" + str(sector["range_pct"][1]) +
            "% lap | " + str(sector["samples"]) + " samples | avg |LatAccel| " +
            f'{sector["lateral_abs_mean_ms2"] or 0:.2f} m/s²' +
            " | braking share " + f'{100*(sector["braking_share"] or 0):.0f}%' +
            " | throttle share " + f'{100*(sector["throttle_share"] or 0):.0f}%'
        )
    lines.append("")
    if result.get("phase_evidence"):
        lines.append(phase_report(result["phase_evidence"]))
    lines.extend(["", "LIMITATIONS:", *["• " + w for w in result["warnings"]]])
    return "\n".join(lines)
