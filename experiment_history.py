"""Automatically link future complete, incident-free laps to applied setup hashes.

Local, read-only relative to iRacing; explicitly rejects comparing mixed
configs, unmatched sessions, unknown incident histories or unverified tech.
"""
import json
import math
import sqlite3
import time

from garage_tech import setup_fingerprint
from garage_control_catalog import classify_field
from garage_sheet import flatten_setup
from v8_garage_profiles import car_id

MIN_LAP_SAMPLES = 80


def create_experiment_tables(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS experiment_laps ("
        "captured REAL, car_id TEXT, track TEXT, session TEXT, "
        "build TEXT, ruleset TEXT, setup_hash TEXT, lap_no INTEGER, "
        "lap_seconds REAL, tech_status TEXT, controls_json TEXT)"
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_experiment_identity ON "
        "experiment_laps (car_id, track, session, build, ruleset, captured)"
    )


def _controls(car, setup):
    return {
        "/".join(path): value
        for path, value in flatten_setup(setup)
        if classify_field(car, path)["kind"] != "readout"
    } if isinstance(setup, dict) else {}


class LapEvidenceTracker:
    """A lap is eligible only if setup stays unchanged across covered sectors."""
    def __init__(self):
        self.identity = None
        self.laps = {}

    def sample(self, *, car, track, session, build, ruleset, setup,
               telemetry, tech_status="unknown"):
        identity = (car_id(car), str(track), str(session),
                    str(build or ""), str(ruleset or ""))
        if identity != self.identity:
            self.identity = identity
            self.laps = {}
        lap = telemetry.get("Lap")
        if (car_id(car) is None or not isinstance(lap, int) or isinstance(lap, bool)
                or telemetry.get("IsOnTrack") is not True
                or telemetry.get("OnPitRoad") is True):
            return
        pct = telemetry.get("LapDistPct")
        if (not isinstance(pct, (float, int)) or isinstance(pct, bool)
                or not math.isfinite(pct) or not 0 <= pct <= 1):
            return
        fp = setup_fingerprint(car, track, setup, version=build, ruleset=ruleset)
        if fp is None:
            return
        item = self.laps.setdefault(lap, {
            "setup_hash": fp, "controls": _controls(car, setup),
            "min_pct": 1, "max_pct": 0, "samples": 0,
            "incidents": [], "tech": set(), "mutated": False,
            "identity": identity,
        })
        if item["setup_hash"] != fp:
            item["mutated"] = True
        item["min_pct"] = min(item["min_pct"], pct)
        item["max_pct"] = max(item["max_pct"], pct)
        item["samples"] += 1
        incidents = telemetry.get("PlayerCarMyIncidentCount")
        if isinstance(incidents, int) and not isinstance(incidents, bool):
            item["incidents"].append(incidents)
        item["tech"].add(tech_status)
        # Keep a few most recent laps to avoid growth during long sessions.
        if len(self.laps) > 12:
            oldest = min(self.laps)
            if oldest != lap:
                self.laps.pop(oldest, None)

    def finalize(self, lap):
        item = self.laps.pop(lap, None)
        if item is None:
            return None
        incidents = item["incidents"]
        incident_clean = bool(incidents) and max(incidents) == min(incidents)
        coverage = (
            item["samples"] >= MIN_LAP_SAMPLES and
            item["min_pct"] <= .09 and item["max_pct"] >= .91
        )
        if not coverage or item["mutated"] or not incident_clean:
            return {"eligible": False, "reason": (
                "incomplete_coverage" if not coverage else
                "setup_changed_during_lap" if item["mutated"] else
                "incidents_or_missing_incident_evidence"
            )}
        return {
            "eligible": True, "setup_hash": item["setup_hash"],
            "controls": item["controls"], "identity": item["identity"],
            "tech_status": "passed" if item["tech"] == {"passed"} else
                           "failed" if "failed" in item["tech"] else "unknown",
        }


def record_completed_lap(db, *, evidence, summary, clock=None):
    """Persist exact matched-session clean lap, never reconstruct old DB links."""
    if not evidence or not evidence.get("eligible"):
        return False
    duration = summary.get("time") if isinstance(summary, dict) else None
    if (not isinstance(duration, (int, float)) or isinstance(duration, bool)
            or not math.isfinite(duration) or not 25 <= duration <= 1800):
        return False
    car, track, session, build, ruleset = evidence["identity"]
    create_experiment_tables(db)
    db.execute(
        "INSERT INTO experiment_laps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (float(time.time() if clock is None else clock),
         car, track, session, build, ruleset, evidence["setup_hash"],
         int(summary.get("lap")), float(duration),
         evidence["tech_status"],
         json.dumps(evidence["controls"], sort_keys=True)),
    )
    return True


def _is_safe_change_group(before, after):
    changed = {
        k for k in set(before) | set(after)
        if before.get(k) != after.get(k)
    }
    if not changed:
        return False, 0
    if len(changed) == 1:
        return True, 1
    if len(changed) != 2:
        return False, len(changed)
    # A pair is one engineering system only if symmetric L/R same leaf
    # and same values. Otherwise multi-setting test is confounded.
    a,b = sorted(changed)
    def side(name):
        l = name.lower()
        for label in ("leftfront", "rightfront", "leftrear", "rightrear"):
            if label in l:
                return label
        return None
    sides = {side(a), side(b)}
    same_leaf = a.split("/")[-1].lower() == b.split("/")[-1].lower()
    paired = sides in ({"leftfront", "rightfront"},
                       {"leftrear", "rightrear"})
    return bool(paired and same_leaf and
                before.get(a) == before.get(b) and
                after.get(a) == after.get(b)), 2


def linked_results(db, *, car, track, session, build, ruleset, min_laps=2):
    """Compare two most recent contiguous setup phases, same exact identity.

    Every lap must be complete and incident-free and linked during live SDK
    capture. A/B speed alone cannot prove handling improvement or causation.
    """
    create_experiment_tables(db)
    identity = (car_id(car), str(track), str(session),
                str(build or ""), str(ruleset or ""))
    if identity[0] is None:
        return {"status": "unsupported_car"}
    rows = db.execute(
        "SELECT setup_hash, lap_seconds, tech_status, controls_json "
        "FROM experiment_laps WHERE car_id=? AND track=? AND session=? "
        "AND build=? AND ruleset=? ORDER BY captured", identity).fetchall()
    if not rows:
        return {"status": "no_linked_laps", "lap_count": 0}
    runs = []
    for fp, secs, tech, controls in rows:
        if not runs or runs[-1]["hash"] != fp:
            runs.append({"hash": fp, "laps": [], "tech": [],
                         "controls": json.loads(controls)})
        runs[-1]["laps"].append(float(secs))
        runs[-1]["tech"].append(tech)
    if len(runs) < 2:
        return {"status": "only_one_setup", "lap_count": len(rows)}
    old, new = runs[-2:]
    ok_group, changes = _is_safe_change_group(old["controls"], new["controls"])
    if len(old["laps"]) < min_laps or len(new["laps"]) < min_laps:
        return {"status": "insufficient_linked_laps",
                "before_count": len(old["laps"]), "after_count": len(new["laps"])}
    if not ok_group:
        return {"status": "multiple_or_unattributed_control_changes",
                "changed_controls": changes,
                "before_count": len(old["laps"]), "after_count": len(new["laps"])}
    if set(old["tech"] + new["tech"]) != {"passed"}:
        return {"status": "tech_pass_not_verified_for_all_laps",
                "before_count": len(old["laps"]), "after_count": len(new["laps"])}
    before_mean = sum(old["laps"]) / len(old["laps"])
    after_mean = sum(new["laps"]) / len(new["laps"])
    return {
        "status": "measured_ab_comparison_not_causal",
        "before_count": len(old["laps"]), "after_count": len(new["laps"]),
        "before_mean_seconds": round(before_mean, 4),
        "after_mean_seconds": round(after_mean, 4),
        "after_minus_before_seconds": round(after_mean - before_mean, 4),
        "changes_in_experiment_group": changes,
        "setup_identity_linked": True, "tech_pass_verified_on_sampled_laps": True,
        "handling_improvement_proven": False,
        "warnings": [
            "Measured speed change is not proof of the suspension/tire cause.",
            "Control tire wear, fuel, traffic, weather, track state and driver input.",
            "Repeat A/B/A if practical before treating the result as stable.",
        ],
    }


def linked_results_report(result):
    if result.get("status") != "measured_ab_comparison_not_causal":
        return ("AUTOMATIC SETUP-LINKED A/B: " + str(result.get("status")) +
                ". Exact car, track, session, build and ruleset, "
                "2+ clean laps per setup, one control group and reported "
                "tech pass are required.")
    return (
        "AUTOMATIC SETUP-LINKED A/B — OBSERVED NOT CAUSAL\n" +
        "Clean laps: " + str(result["before_count"]) + " vs " +
        str(result["after_count"]) + "\n" +
        "Mean: " + f'{result["before_mean_seconds"]:.3f}' + "s -> " +
        f'{result["after_mean_seconds"]:.3f}' + "s\n" +
        "After - before: " + f'{result["after_minus_before_seconds"]:+.3f}' +
        "s. Same car/track/session/build/ruleset and tech pass; still "
        "review conditions and handling evidence before keep/revert."
    )
