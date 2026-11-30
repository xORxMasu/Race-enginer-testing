"""Offline V8 setup-coach scenario simulation, not vehicle physics.

Synthetic observations exercise the real assessment and garage recommendation
safety gates against a supplied setup snapshot (including parsed iRacing HTML).
Nothing is written to iRacing, and no lap-time gain is predicted.
"""
from dataclasses import dataclass
from copy import deepcopy
from garage_sheet import suggested_rows
from setup_assessment import rank_investigations
from v8_garage_profiles import car_id


@dataclass(frozen=True)
class Scenario:
    name: str
    findings: tuple
    expected: tuple
    purpose: str


def observed(topic, laps=4, votes=3, signal=None):
    return {"setting": topic, "laps": laps, "votes": votes,
            "signal": signal or ("Synthetic " + topic + " observation"),
            "pct": 40.0}


SCENARIOS = (
    Scenario("Mid-corner front-grip concern",
             (observed("Front grip"),), ("front grip",),
             "Inspect front suspension without assuming understeer from steering alone"),
    Scenario("On-throttle rear traction concern",
             (observed("Rear traction"),), ("rear traction",),
             "Investigate rear springs and damping, not just the rear anti-roll bar"),
    Scenario("Braking entry concern",
             (observed("Braking stability"),), ("braking stability",),
             "Inspect brake-bias area while requiring driver confirmation"),
    Scenario("Multiple recurring concerns",
             (observed("Front grip"), observed("Rear traction"),
              observed("Braking stability")),
             ("front grip", "rear traction", "braking stability"),
             "Retain independent investigation topics"),
    Scenario("Only two clean laps",
             (observed("Rear traction", laps=2, votes=2),), (),
             "Block premature setup advice"),
    Scenario("Driver-input-only evidence",
             (observed("Driver technique"),), (),
             "Do not prescribe chassis changes based on driver inputs alone"),
    Scenario("Contradictory weak observations",
             (observed("Front grip", laps=4, votes=1),
              observed("Rear traction", laps=4, votes=1)), (),
             "Do not choose a hardware cause from conflicting weak data"),
)


def simulate(scenario, setup, *, car="v8supercars holden2014", open_setup=True):
    """Run diagnostic and garage safety logic against independent synthetic findings.

    open_setup=False represents a fixed/locked setup session. The investigation
    report remains useful; all adjustment instructions remain forbidden.
    """
    if not isinstance(scenario, Scenario):
        raise TypeError("Expected Scenario")
    current = deepcopy(setup)
    diagnostics = rank_investigations(scenario.findings, car=car)
    if not open_setup:
        return {
            "scenario": scenario.name, "purpose": scenario.purpose,
            "car_supported": car_id(car) is not None, "open_setup": False,
            "topics": tuple(str(f["setting"]).lower() for f in diagnostics),
            "inspect_paths": (), "numeric_targets": (),
            "result": "locked_session_diagnostics_only",
            "input_setup_unchanged": current == setup,
        }
    rows = suggested_rows(current, diagnostics, car=car)
    flagged = [r for section in rows.values() for r in section if r.get("reason")]
    proposed = [r for r in flagged if r["suggested"] != "Inspect only — no verified target"]
    return {
        "scenario": scenario.name, "purpose": scenario.purpose,
        "car_supported": car_id(car) is not None, "open_setup": True,
        "topics": tuple(str(f["setting"]).lower() for f in diagnostics),
        "inspect_paths": tuple(tuple(r["path"]) for r in flagged),
        "numeric_targets": tuple(r["suggested"] for r in proposed),
        "result": "inspection_only" if flagged else "insufficient_or_unmatched_evidence",
        "input_setup_unchanged": current == setup,
    }


def run_suite(setup, *, car="v8supercars holden2014"):
    """Summarize expected behavior of synthetic coaching cases."""
    return tuple(simulate(s, setup, car=car) for s in SCENARIOS)


def main(argv=None):
    """Run dry-run scenarios against an exported setup without changing it."""
    import argparse
    import json
    from pathlib import Path
    from iracing_setup_export import parse_export

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("garage_export", help="iRacing Garage Export .htm path")
    args = parser.parse_args(argv)
    exported = parse_export(Path(args.garage_export).read_bytes())
    output = {
        "car": exported["car"], "track": exported["track"],
        "setup_name": exported["setup_name"],
        "type": "synthetic_logic_test_not_vehicle_physics",
        "legal_values_verified": False,
        "scenarios": run_suite(exported["setup"], car=exported["car"]),
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
