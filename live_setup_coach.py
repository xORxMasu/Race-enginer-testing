"""Continuous live driving status for the existing Race Engineer interface.

The SDK stream is analyzed in the active iRacing session; this module only
formats evidence progress. It never fabricates setup targets or commands garage
writes. Simulations remain regression tests, not the production data path.
"""
from v8_garage_profiles import car_id

REQUIRED_LAPS = 3


def live_coaching_status(car, telemetry, corner_analyzer, plan):
    """Return an accurate on-track or garage progress summary."""
    supported = car_id(car) is not None
    if not supported:
        return "Unsupported car for legacy V8 setup coaching. Telemetry remains available."
    values = telemetry if isinstance(telemetry, dict) else {}
    clean = len(corner_analyzer.recent)
    try:
        pct = float(values.get("LapDistPct", 0))
    except (ValueError, TypeError):
        pct = 0.0
    pct = max(0.0, min(1.0, pct))
    in_car = values.get("IsOnTrack") is True and values.get("OnPitRoad") is not True
    def measured(key):
        value = values.get(key)
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    lat = measured("LatAccel")
    speed = measured("Speed")
    brake = measured("Brake")
    throttle = measured("Throttle")
    cornering = (
        in_car and lat is not None and speed is not None
        and abs(lat) >= 2.3 and speed >= 9.0
    )
    if not in_car:
        phase = "Garage review"
    elif not cornering:
        phase = "Straight / transition (corner phase not detected)"
    elif brake is not None and brake >= .12:
        phase = "Braking / corner entry observed"
    elif throttle is not None and throttle >= .45:
        phase = "On-throttle corner exit observed"
    else:
        phase = "Steady / transitional cornering observed"
    live = (
        "ON TRACK — analyzing live corner / suspension signals"
        if in_car else "GARAGE — showing saved run evidence"
    )
    findings, evidence_note = corner_analyzer.findings()
    repeated = len(findings)
    if plan.pending_new_laps:
        stage = (
            "AFTER SETUP CHANGE — comparing new clean laps "
            f"({plan.clean_laps_since_change}/2)"
        )
    elif plan.pinned_findings:
        stage = (
            f"{len(plan.pinned_findings)} investigation(s) retained for garage review. "
            "No unverified numerical target is authorized."
        )
    elif clean < REQUIRED_LAPS:
        stage = (
            f"Collecting automatically: {clean}/{REQUIRED_LAPS} completed "
            "clean corner traces. No restart or manual upload required."
        )
    elif repeated:
        stage = (
            f"{repeated} repeated corner signal(s) detected. "
            "Evaluate driver technique and verified garage controls."
        )
    else:
        stage = evidence_note or "No repeated handling observation yet."
    return (
        f"{live}\n"
        f"Current lap distance: {pct * 100:.1f}%\n"
        f"Current phase: {phase}\n"
        f"Complete clean corner traces: {clean}\n"
        f"{stage}"
    )
