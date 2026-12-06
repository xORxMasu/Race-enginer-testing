"""GR86 lap-phase measurements from recorded iRacing samples.

Every output is an observation, NOT proof of oversteer/understeer, a causal
garage control or a vehicle model. Lap-position bins are not named corners.
"""
from collections import defaultdict
import math
from statistics import median

MIN_COMPLETE_SAMPLES = 120
MIN_DISTINCT_BINS = 16
MIN_REPEATED_LAPS = 3
MIN_PRELIMINARY_LAPS = 2
MAX_EVENTS = 12

PHASES = ("braking_turn", "coast_turn", "power_turn")
SHOCKS = ("LFshockVel", "RFshockVel", "LRshockVel", "RRshockVel")


def finite(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _phase(t):
    speed, lat, steer = (finite(t.get(x)) for x in (
        "Speed", "LatAccel", "SteeringWheelAngle"))
    if speed is None or not 7 < speed < 110 or lat is None or abs(lat) > 28:
        return None
    if steer is None or abs(steer) > 3.5 or abs(steer) < .035 or abs(lat) < 2.0:
        return None
    brake, throttle = finite(t.get("Brake")), finite(t.get("Throttle"))
    if brake is None or throttle is None or not 0 <= brake <= 1 or not 0 <= throttle <= 1:
        return None
    if brake >= .18:
        return "braking_turn"
    if throttle >= .55:
        return "power_turn"
    return "coast_turn"


def _sample_metric(t):
    steer, yaw, lat, speed = [finite(t.get(x)) for x in (
        "SteeringWheelAngle", "YawRate", "LatAccel", "Speed")]
    if None in (steer, yaw, lat, speed) or abs(yaw) > 2.5:
        return None
    # Absolute yaw/steering and steering demand are empirical proxies only.
    # With no steering rack ratio/slip angle, do not interpret as tire slip.
    shocks = {}
    for name in SHOCKS:
        v = finite(t.get(name))
        shocks[name] = abs(v) if v is not None and abs(v) < 1.5 else None
    return {
        "steer": abs(steer), "yaw": abs(yaw),
        "lat": abs(lat), "speed": speed,
        "steering_demand": abs(steer) / max(abs(lat), 2.0),
        "yaw_per_steer": abs(yaw) / max(abs(steer), .035),
        "shocks": shocks,
    }


def _med(items, key):
    values = [item[key] for item in items if item.get(key) is not None]
    return median(values) if values else None


def analyze_phases(records, *, max_samples=200_000):
    """records: iterable (session, captured, track, telemetry) for one car.

    Quality gates use lap distance coverage, incident deltas, and repetition.
    Snapshots from different sessions are NOT compared as one repeat group.
    """
    laps = defaultdict(list)
    for index, (session, captured, track, telemetry) in enumerate(records):
        if index >= max_samples:
            raise ValueError("Too many samples to analyze safely.")
        if not isinstance(telemetry, dict):
            continue
        if telemetry.get("IsOnTrack") is not True or telemetry.get("OnPitRoad") is True:
            continue
        lap = telemetry.get("Lap")
        pct = finite(telemetry.get("LapDistPct"))
        if isinstance(lap, bool) or not isinstance(lap, int) or pct is None or not 0 <= pct <= 1:
            continue
        speed = finite(telemetry.get("Speed"))
        if speed is None or speed < 5:
            continue
        laps[(str(track), str(session), lap)].append((float(captured), pct, telemetry))
    complete = {}
    exclusions = defaultdict(int)
    for key, rows in laps.items():
        rows.sort(key=lambda x: x[0])
        pcts = [row[1] for row in rows]
        bins = {min(19, int(p*20)) for p in pcts}
        if (len(rows) < MIN_COMPLETE_SAMPLES or min(pcts) > .085
                or max(pcts) < .915 or len(bins) < MIN_DISTINCT_BINS):
            exclusions["incomplete_lap"] += 1
            continue
        # A rising incident count within a lap disqualifies that lap.
        incidents = [finite(t.get("PlayerCarMyIncidentCount")) for _, _, t in rows]
        seen = [x for x in incidents if x is not None]
        if seen and max(seen) > min(seen):
            exclusions["incident_lap"] += 1
            continue
        complete[key] = rows
    # For each exact track/session/5%-distance/phase, form a per-lap median;
    # this avoids crediting one slow, sampled-heavy lap with extra votes.
    by_phase = defaultdict(lambda: defaultdict(list))
    for (track, session, lap), rows in complete.items():
        sub = defaultdict(list)
        for _, pct, telem in rows:
            phase = _phase(telem)
            if phase is None:
                continue
            metric = _sample_metric(telem)
            if metric is None:
                continue
            sector = min(19, int(pct * 20))
            sub[(sector, phase)].append(metric)
        for (sector, phase), observations in sub.items():
            if len(observations) < 4:
                continue
            metric = {
                "steer": _med(observations, "steer"),
                "yaw": _med(observations, "yaw"),
                "lat": _med(observations, "lat"),
                "speed": _med(observations, "speed"),
                "steering_demand": _med(observations, "steering_demand"),
                "yaw_per_steer": _med(observations, "yaw_per_steer"),
                "shocks": {
                    name: median([x["shocks"][name] for x in observations
                                   if x["shocks"][name] is not None])
                    if any(x["shocks"][name] is not None for x in observations)
                    else None for name in SHOCKS
                },
            }
            by_phase[(track, session, sector, phase)][lap] = metric
    events = []
    for (track, session, sector, phase), lap_data in by_phase.items():
        if len(lap_data) < MIN_PRELIMINARY_LAPS:
            continue
        points = list(lap_data.values())
        steerdemand = _med(points, "steering_demand")
        steering = _med(points, "steer")
        lat = _med(points, "lat")
        yaw = _med(points, "yaw")
        speed = _med(points, "speed")
        if None in (steerdemand, steering, lat, yaw, speed):
            continue
        # Sample variability is reported as data quality, not handling proof.
        demand = sorted(x["steering_demand"] for x in points)
        variation = (max(demand)-min(demand)) / max(median(demand), .001)
        shock = {}
        for name in SHOCKS:
            values = [x["shocks"][name] for x in points if x["shocks"][name] is not None]
            shock[name] = median(values) if values else None
        events.append({
            "track": track, "session": session,
            "range_pct": [sector*5, sector*5+5], "phase": phase,
            "repeated_clean_laps": len(lap_data),
            "speed_mps": round(speed, 3),
            "lateral_abs_ms2": round(lat, 3),
            "steering_abs_rad": round(steering, 4),
            "yaw_abs_rad_s": round(yaw, 4),
            "steering_demand_rad_per_ms2": round(steerdemand, 5),
            "relative_lap_variation": round(variation, 3),
            "shock_abs_mps_medians": shock,
            "quality": (
                "preliminary_two_clean_laps"
                if len(lap_data) < MIN_REPEATED_LAPS else
                "repeatable_phase_observation" if variation <= .55
                else "variable_input_or_conditions"
            ),
            "handling_fault_proven": False,
        })
    # Sort by repeatability then measured lateral load, NOT claimed lap benefit.
    events.sort(key=lambda x: (x["quality"] != "repeatable_phase_observation",
                               -x["repeated_clean_laps"],
                               -x["lateral_abs_ms2"], x["range_pct"][0]))
    eligible = [x for x in events if x["quality"] == "repeatable_phase_observation"]
    preliminary = [x for x in events if x["quality"] == "preliminary_two_clean_laps"]
    return {
        "qualified_clean_laps": len(complete),
        "per_track_session_qualified_laps": {
            track + " / " + sess: sum(1 for t,s,_ in complete if t==track and s==sess)
            for track,sess,_ in complete
        },
        "excluded_lap_counts": dict(exclusions),
        "phase_events": events[:MAX_EVENTS],
        "phase_event_total": len(events),
        "quality_gated_phase_events": len(eligible),
        "preliminary_phase_events": len(preliminary),
        "phase_distribution": {
            phase: sum(1 for x in eligible if x["phase"]==phase)
            for phase in PHASES
        },
        "confirmed_understeer": False, "confirmed_oversteer": False,
        "wheel_slip_measured": False,
        "interpretation": (
            "Repeated braking/coast/power cornering measurements are engineering "
            "evidence. Without calibrated steering ratio, tire slip angles, "
            "driver demand and controlled setup identity, no understeer/"
            "oversteer cause, tire optimum or legal setup change is proven."
        ),
    }


def phase_report(report):
    lines = [
        "GR86 PHASE-AWARE HANDLING EVIDENCE",
        "Qualified clean lap groups: " + str(report["qualified_clean_laps"]),
        "Observed phase/position groups: " + str(report["phase_event_total"]) +
        " (" + str(report["quality_gated_phase_events"]) +
        " qualifying 3+-lap groups, " +
        str(report.get("preliminary_phase_events", 0)) +
        " preliminary 2-lap groups)",
    ]
    for event in report["phase_events"][:10]:
        lines.append(
            "  " + event["track"] + " " +
            str(event["range_pct"][0]) + "-" + str(event["range_pct"][1]) +
            "%: " + event["phase"] + " | " +
            str(event["repeated_clean_laps"]) + " laps | |LatAccel| " +
            f'{event["lateral_abs_ms2"]:.1f}' + " m/s² | steering " +
            f'{event["steering_abs_rad"]:.2f}' + " rad | " +
            event["quality"])
    if report.get("preliminary_phase_events") and not report["quality_gated_phase_events"]:
        lines.append(
            "PRELIMINARY ONLY: two clean full laps do not establish a "
            "repeatable handling fault. No numeric tuning action is authorized.")
    lines.extend(["", report["interpretation"]])
    return "\n".join(lines)
