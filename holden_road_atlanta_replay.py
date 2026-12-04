"""Deterministic Holden/Road Atlanta frame replay through REAL Race Engineer modules.

This is NOT a simulated vehicle physics engine and NOT a real iRacing session.
All lap times, steering events, suspension readings, and car speeds are invented
and explicitly labeled as test inputs. No lap time is calculated by the program.

Reproduce:
    python holden_road_atlanta_replay.py --output-dir replay-proof

This exercises the same LapAnalyzer, CornerAnalyzer, SetupPlan,
DynamicsAnalyzer, offline builder, and live status functions used in the app.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from math import sin
from pathlib import Path

from auto_corner import CornerAnalyzer
from car_dynamics import DynamicsAnalyzer
from garage_sheet import suggested_rows
from lap_analysis import LapAnalyzer
from live_setup_coach import live_coaching_status
from offline_setup_builder import build_candidate
from setup_assessment import rank_investigations
from setup_plan import SetupPlan

CAR = "v8supercars holden2014"
TRACK = "Road Atlanta Full Course"
SESSION = 7
SAMPLE_HZ = 20
# Preset illustrative test data. NOT iRacing lap-time or performance predictions.
LAP_TIMES_S = (84.900, 84.550, 84.320, 84.410, 84.180)
BASELINE = {
    "Chassis": {
        "Front": {
            "BrakePressureBias": "53.9%", "ARBArmSetting": "1",
        },
        "Rear": {"ARBArmSetting": "2", "WingSetting": "22.5 deg"},
        "LeftFront": {"SpringRate": "743 lbs/in", "LSCompDamping": "5 clicks"},
        "RightFront": {"SpringRate": "743 lbs/in"},
        "LeftRear": {"SpringRate": "629 lbs/in", "LSRbdDamping": "12 clicks"},
        "RightRear": {"SpringRate": "629 lbs/in"},
    },
    "Tires": {
        "LeftFront": {"ColdPressure": "20.5 psi", "LastHotPressure": "23.4 psi"},
    },
}

# Generic invented corner zones for a repeatability test, NOT the
# real Road Atlanta corner map or the real Holden's handling response.
PHASE_ZONES = (
    (0.11, 0.18, "entry"),
    (0.36, 0.44, "mid"),
    (0.72, 0.80, "exit"),
)


def format_time(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:06.3f}"


def frame(lap, index, frame_count, session_start, duration, last_lap):
    pct = index / frame_count
    phase = next(
        (name for a, b, name in PHASE_ZONES if a <= pct < b), "straight"
    )
    # Every ~1.7s in the chosen corner, a discrete 0.12-radian
    # steering pulse creates two measurable changes. THIS IS SYNTHETIC.
    pulse = 0.12 if index % 35 in (5, 6) else 0.0
    if phase == "entry":
        speed, steer, lat, brake, throttle = 36.0, 0.17 + pulse, 5.3, 0.26, 0.0
    elif phase == "mid":
        speed, steer, lat, brake, throttle = 39.0, -(0.19 + pulse), -5.1, 0.0, 0.24
    elif phase == "exit":
        speed, steer, lat, brake, throttle = 41.0, 0.15 + pulse, 5.4, 0.0, 0.71
    else:
        speed, steer, lat, brake, throttle = 52.0, 0.005, 0.22, 0.0, 0.88

    values = {
        "SessionNum": SESSION, "Lap": lap, "LapDistPct": pct,
        "SessionTime": session_start + index * duration / (round(duration * SAMPLE_HZ)),
        "LapLastLapTime": last_lap,
        "IsOnTrack": True, "IsOnTrackCar": True, "OnPitRoad": False,
        "PlayerTrackSurface": 3, "PlayerCarMyIncidentCount": 0,
        "Speed": speed, "SteeringWheelAngle": steer,
        "YawRate": 0.20 if phase != "straight" else 0.009,
        "LatAccel": lat, "LongAccel": -2.0 if brake else 0.9,
        "Throttle": throttle, "Brake": brake, "VertAccel": 9.81,
        "Roll": 0.03 if phase != "straight" else 0.005,
    }
    for wheel, offset in (("LF", 0.0), ("RF", .012), ("LR", .007), ("RR", .014)):
        values[wheel + "shockVel"] = (
            .02 + offset + .055 * abs(sin(index / 16.0 + offset))
        )
        values[wheel + "shockDefl"] = (
            .018 + offset / 5 + .003 * sin(index / 24.0 + offset)
        )
        values[wheel + "rideHeight"] = (
            .076 + offset / 8 - .005 * abs(sin(index / 37.0 + offset))
        )
        values[wheel + "speed"] = speed * (
            1.01 if wheel in ("LR", "RR") else 1.001
        )
    return values


def replay():
    """Execute real analysis functions and record each output, no mocked advice."""
    corners = CornerAnalyzer()
    laps = LapAnalyzer()
    dynamics = DynamicsAnalyzer()
    plan = SetupPlan()
    plan.set_mode("Build Setup")
    plan.reset_identity((CAR, TRACK, SESSION))
    baseline_original = deepcopy(BASELINE)
    snapshots = []
    lap_boundary_accepted = []
    total_frames = 0
    start = 120.0

    # Plus the first 1.5s of lap 6: LapAnalyzer intentionally waits >1s
    # after the timing line before confirming SDK LapLastLapTime.
    for lap in range(1, len(LAP_TIMES_S) + 2):
        complete = lap <= len(LAP_TIMES_S)
        duration = LAP_TIMES_S[lap - 1] if complete else 84.0
        frame_count = round(duration * SAMPLE_HZ)
        if not complete:
            frame_count = 32
            # Keep the lap-distance fraction consistent with 84 s:
            full_frame_count = round(84 * SAMPLE_HZ)
        else:
            full_frame_count = frame_count
        last_time = LAP_TIMES_S[lap - 2] if lap > 1 else -1.0
        for index in range(frame_count):
            v = frame(lap, index, full_frame_count, start, duration, last_time)
            total_frames += 1
            closed = corners.sample(CAR, TRACK, v)
            if closed:
                findings, _ = corners.findings()
                plan.capture(findings, BASELINE)
                lap_boundary_accepted.append(lap - 1)
            dynamics.sample(CAR, TRACK, v)
            lap_record = laps.sample(CAR, TRACK, v)
            if lap_record is not None:
                findings, note = corners.findings()
                eligible = rank_investigations(findings, car=CAR)
                rows = plan.rows(BASELINE, findings)
                marked = [
                    {
                        "path": list(row["path"]),
                        "current": row["current"],
                        "suggested": row["suggested"],
                        "reason": row["reason"],
                    }
                    for group in rows.values() for row in group
                    if row.get("reason")
                ]
                snapshots.append({
                    "lap": lap_record["lap"],
                    "lap_time_s": lap_record["time"],
                    "lap_time": format_time(lap_record["time"]),
                    "validated_timing_laps": len(laps.recent),
                    "accepted_clean_corner_traces": len(corners.recent),
                    "repeatable_signals": [
                        {
                            "setting": f["setting"],
                            "pct": f["pct"],
                            "votes": f["votes"],
                            "laps": f["laps"],
                        } for f in findings
                    ],
                    "setup_investigations_eligible": [f["setting"] for f in eligible],
                    "pinned_for_garage": [f["setting"] for f in plan.pinned_findings],
                    "garage_rows_flagged": marked,
                    "verified_numeric_targets": [
                        row for row in marked
                        if row["suggested"] != "Inspect only — no verified target"
                    ],
                    "plan_message": plan.note,
                    "live_status_excerpt": live_coaching_status(
                        CAR, v, corners, plan
                    ),
                })
        start += duration

    findings, last_note = corners.findings()
    eligible = rank_investigations(findings, car=CAR)
    builder = build_candidate(
        BASELINE, car=CAR, track=TRACK, goal="balanced",
        session_type="race", options=(), open_setup=True,
        supported_topics=[x["setting"] for x in eligible],
    )
    # Preserve the saved investigations when entering the garage.
    plan.enter_garage(findings, BASELINE)
    garage_status = live_coaching_status(
        CAR, {"IsOnTrack": False, "OnPitRoad": True, "LapDistPct": 0.0},
        corners, plan
    )
    observations, dynamics_note = dynamics.observations()
    timing = [item["time"] for item in laps.recent]
    assert baseline_original == BASELINE
    assert builder["candidate_setup"] == BASELINE
    assert len(snapshots) == len(LAP_TIMES_S), (
        f"Expected 5 timed laps, got {len(snapshots)}"
    )
    assert lap_boundary_accepted == list(range(1, len(LAP_TIMES_S) + 1)), (
        f"Unexpected rejected clean corner laps: {lap_boundary_accepted}"
    )
    assert all(abs(a - b) < 0.001 for a, b in zip(timing, LAP_TIMES_S))
    assert all(not x["verified_numeric_targets"] for x in snapshots)
    assert not builder["changes"]
    assert snapshots[0]["accepted_clean_corner_traces"] == 1
    assert snapshots[1]["accepted_clean_corner_traces"] == 2
    assert not snapshots[1]["setup_investigations_eligible"]
    assert len(snapshots[2]["setup_investigations_eligible"]) >= 1
    assert snapshots[2]["pinned_for_garage"]
    assert "retained for garage review" in garage_status
    assert any(m["metric"] == "p95 shock velocity" for m in observations)

    fingerprint = hashlib.sha256(json.dumps({
        "car": CAR, "track": TRACK, "session": SESSION,
        "lap_times": LAP_TIMES_S, "baseline": BASELINE,
        "corner_zones": PHASE_ZONES, "hz": SAMPLE_HZ,
    }, sort_keys=True).encode("utf-8")).hexdigest()

    return {
        "simulation_kind": "deterministic_synthetic_telemetry_replay_not_vehicle_physics",
        "real_iracing_connected": False,
        "car": "2014 Holden VF Commodore",
        "car_path": CAR,
        "track_label": TRACK,
        "track_geometry": "generic invented corner zones, not a mapped track model",
        "source_of_lap_times": "hard-coded illustrative test inputs; not predicted by Race Engineer",
        "sample_rate_target_hz": SAMPLE_HZ,
        "frames_processed": total_frames,
        "data_sha256": fingerprint,
        "input_lap_times_s": list(LAP_TIMES_S),
        "timing_laps_accepted": len(snapshots),
        "clean_corner_traces_accepted": len(corners.recent),
        "lap_snapshots": snapshots,
        "lap_analysis_summary": laps.summary(),
        "corner_analysis_report": corners.report(),
        "dynamics_sample_count": len(dynamics.samples),
        "dynamics": observations,
        "dynamics_note": dynamics_note,
        "garage_review_status": garage_status,
        "builder_status": builder["status"],
        "builder_verified_controls": builder["verified_controls"],
        "builder_proposed_changes": builder["changes"],
        "baseline_unchanged": builder["candidate_setup"] == baseline_original,
        "qualifications": [
            "This replays synthetic SDK-shaped data through the real Python analysis modules.",
            "No car handling, speed, lap time or setup improvement is physically simulated.",
            "Positions are invented test zones and are not Road Atlanta turn locations.",
            "Clean means only that the simulated samples meet the software's validation gates.",
            "The current garage lacks verified legal options; no exact adjustments are authorized.",
        ],
    }


def markdown_report(result):
    lines = [
        "# Holden VF / Road Atlanta Full Course — reproducible synthetic replay",
        "",
        "**Proof type:** GitHub Actions execution of the actual Race Engineer analysis code.",
        "**Not proof of:** iRacing lap time, car performance, lap-time improvement, or correct setup.",
        "",
        "**Input conditions:** all frames are synthetic, 20-Hz target, on-track=True, ",
        "incident count=0, no pit frames, no real iRacing connected.",
        "",
        "| Fictional clean lap | Entered time | Timing analyzer | Clean corner traces | Qualified topics | Pinned investigations | Exact targets |",
        "|---:|---:|---:|---:|---|---|---:|",
    ]
    for x in result["lap_snapshots"]:
        lines.append(
            f"| {x['lap']} | {x['lap_time']} | accepted "
            f"| {x['accepted_clean_corner_traces']} "
            f"| {', '.join(x['setup_investigations_eligible']) or 'None'} "
            f"| {', '.join(x['pinned_for_garage']) or 'None'} "
            f"| {len(x['verified_numeric_targets'])} |"
        )
    lines.extend([
        "",
        "## What the actual modules concluded",
        "",
        "### LapAnalyzer",
        "```text",
        result["lap_analysis_summary"],
        "```",
        "",
        "### CornerAnalyzer",
        "```text",
        result["corner_analysis_report"],
        "```",
        "",
        "### SetupPlan, after entering garage",
        "```text",
        result["garage_review_status"],
        "```",
        "",
        "### Offline builder",
        f"- Status: `{result['builder_status']}`",
        f"- Verified legal controls: {result['builder_verified_controls']}",
        f"- Numeric proposed adjustments: {len(result['builder_proposed_changes'])}",
        f"- Original setup unchanged: {result['baseline_unchanged']}",
        "",
        "### DynamicsAnalyzer (synthetic shock-speed readings)",
    ])
    for x in result["dynamics"]:
        if x["metric"] == "p95 shock velocity":
            lines.append(
                f"- {x['wheel']}: p95 {x['value']:.3f} {x['unit']} "
                f"({x['samples']} synthetic samples)"
            )
    lines.extend([
        "",
        "## Reproducibility",
        "",
        f"- Synthetic inputs SHA-256: `{result['data_sha256']}`",
        f"- SDK-shaped frames processed: {result['frames_processed']}",
        "- Command: `python holden_road_atlanta_replay.py --output-dir replay-proof`",
        "- Machine-readable proof: `holden_road_atlanta_replay.json`.",
        "- GitHub Actions run, console trace and uploaded report are separately verifiable.",
        "",
        "All simulated lap times and suspension values are fabricated inputs. "
        "The source proves the code's reaction to controlled data, not that "
        "the Holden can achieve any particular lap time.",
        "",
    ])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="replay-proof")
    args = parser.parse_args(argv)
    result = replay()
    root = Path(args.output_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / "holden_road_atlanta_replay.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    (root / "holden_road_atlanta_replay.md").write_text(
        markdown_report(result), encoding="utf-8"
    )
    print(markdown_report(result))
    print("RESULT: PASS — actual production analysis modules processed five synthetic clean laps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
