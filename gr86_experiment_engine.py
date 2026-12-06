"""GR86 exact-value A/B experiment planner from two REAL garage exports.

An exported value is witnessed in a setup snapshot, not a verified adjacent
click, maximum/minimum, current tech pass, or promised handling improvement.
"""
from collections import defaultdict
import re

from garage_control_catalog import catalog_setup, compare_export_catalogs
from garage_click_guidance import click_plan
from v8_garage_profiles import car_id

TESTABLE = {
    "Tire starting pressure": ("pressure", "tire operating pressure and grip"),
    "Spring rate": ("springs", "front/rear mechanical support, load transfer and ride height"),
    "Spring perch": ("perch", "ride height, bump-stop clearance and corner weights"),
    "Damper compression": ("compression", "compression transient response and kerb behavior"),
    "Damper rebound": ("rebound", "rebound transient behavior and load transfer"),
    "Anti-roll bar": ("arb", "roll resistance and transient cornering balance"),
    "Toe": ("toe", "alignment, tire scrub and steering response"),
    "Camber": ("camber", "contact-patch use under lateral load"),
    "Bump rubber length": ("bump_rubber", "front bump-stop engagement and platform support"),
    "Wing": ("wing", "rear aero platform, drag and speed"),
}
# Dials may be locked by ruleset; never promote them as numeric control trials
# from exports alone, even when two snapshots display different values.
DIAL_FAMILIES = {"ABS setting", "Traction control setting", "Brake pads", "Tire type"}
# Priority is a review order, not a calibrated car model.
PHASE_REVIEW = {
    "braking_turn": ("toe", "compression", "rebound", "bump_rubber", "camber", "springs", "pressure"),
    "coast_turn": ("camber", "toe", "arb", "springs", "bump_rubber", "rebound", "pressure", "wing"),
    "power_turn": ("toe", "rebound", "compression", "springs", "pressure", "wing", "arb"),
}


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _axle(path):
    joined = _norm(" ".join(path[:-1]))
    if any(x in joined for x in ("leftfront", "rightfront")):
        return "front"
    if any(x in joined for x in ("leftrear", "rightrear")):
        return "rear"
    if "front" in joined:
        return "front"
    if "rear" in joined:
        return "rear"
    return "general"


def _location(path):
    joined = _norm(" ".join(path[:-1]))
    if "leftfront" in joined:
        return "LF"
    if "rightfront" in joined:
        return "RF"
    if "leftrear" in joined:
        return "LR"
    if "rightrear" in joined:
        return "RR"
    return "center"


def _trial_groups(changes):
    groups = defaultdict(list)
    for row in changes:
        family = row.get("family")
        if row.get("kind") != "control_candidate" or family not in TESTABLE:
            continue
        path = row["path"]
        key = (family, _axle(path), _norm(path[-1]))
        groups[key].append(row)
    for (family, axle, leaf), items in sorted(groups.items()):
        # Symmetric LF/RF (or LR/RR) same old and new values must be one
        # *paired* test. Never silently propose an asymmetric spring rate.
        sides = {_location(x["path"]) for x in items}
        paired = sides in ({"LF", "RF"}, {"LR", "RR"})
        for_asymmetric = (
            family == "Spring rate" and sides in ({"LF"}, {"RF"}, {"LR"}, {"RR"})
        )
        if for_asymmetric:
            # The candidate may be legal but require a more nuanced vehicle
            # constraint check; do not prescribe asymmetric spring trials.
            continue
        if paired and len({(x["before"], x["after"]) for x in items}) != 1:
            # Matched but unequal corner values: don't change two sides as a
            # single experiment; they may be coupled by corner weighting.
            if family in {"Spring perch", "Camber"}:
                for item in items:
                    yield family, axle, [item], "independent_corner_review"
                continue
        if paired or len(items) == 1:
            yield family, axle, items, "symmetrical_axle_pair" if paired else "single_control"
        else:
            # Only verified one-at-a-time changes are listed.
            for item in items:
                yield family, axle, [item], "single_control"


def build_observed_gr86_trials(reference_document, current_document, *, phase_evidence=None):
    """Return exact observed alternative experiments, not automatic legal moves."""
    if (car_id(reference_document.get("car")) != "toyota_gr86" or
            car_id(current_document.get("car")) != "toyota_gr86"):
        raise ValueError("Two Toyota GR86 garage exports are required.")
    base = catalog_setup(
        reference_document["setup"], car=reference_document["car"],
        track=reference_document.get("track", ""),
        setup_name=reference_document.get("setup_name", "reference"))
    current = catalog_setup(
        current_document["setup"], car=current_document["car"],
        track=current_document.get("track", ""),
        setup_name=current_document.get("setup_name", "current"))
    diff = compare_export_catalogs(base, current)
    if not diff["same_track"]:
        raise ValueError("Garage experiment reference and current setup must be same track/layout.")
    phase = phase_evidence or {}
    # Race Engineer's historical SQLite stores track display names rather
    # than the iRacing track path. Even if the name resembles the venue,
    # this must not silently assert that the exact layout matches.
    observed_phases = set()
    for event in phase.get("phase_events", ()):
        if _norm(event.get("track")) == _norm(current.get("track")) and (
                event.get("quality") == "repeatable_phase_observation"):
            observed_phases.add(event.get("phase"))
    trials = []
    for family, axle, rows, grouping in _trial_groups(diff["changes"]):
        code, mechanism = TESTABLE[family]
        # Reference -> current comparison: test a one-system *reversion*
        # to independently witnessed reference values.
        changes = [{
            "path": row["path"], "current": row["after"], "test": row["before"],
            "one_click": click_plan(
                car="toyotagr86", path=row["path"],
                current=row["after"], reference=row["before"], clicks=1,
            ),
            "two_click": click_plan(
                car="toyotagr86", path=row["path"],
                current=row["after"], reference=row["before"], clicks=2,
            ),
        } for row in rows]
        relevant = [p for p in PHASE_REVIEW if p in observed_phases and code in PHASE_REVIEW[p]]
        # A spring/perch/bump/ARB test may change unrelated static metrics;
        # unknown ride-height/tech constraints must remain a blocker to
        # automatic application.
        dependencies = ["Keep all unrelated garage controls unchanged",
                        "Validate the target in current iRacing garage",
                        "Run technical inspection before driving",
                        "Compare at least two clean matching laps"]
        if family in ("Spring rate", "Spring perch", "Bump rubber length", "Anti-roll bar"):
            dependencies.insert(1, "Recheck all ride heights, corner weights and bump-stop clearances")
        if family == "Tire starting pressure":
            dependencies.insert(1, "Review tire-temperature history and pressure units")
        if family in ("Damper compression", "Damper rebound"):
            dependencies.insert(1, "Confirm damping index direction and coupled controls")
        trial = {
            "system": family, "axle": axle, "grouping": grouping,
            "changes": changes, "hypothesis": "Sensitivity test: " + mechanism,
            "phase_evidence": relevant,
            "observed_reference_source": reference_document.get("setup_name"),
            "observed_current_source": current_document.get("setup_name"),
            "status": "observed_reference_value_not_verified_current_legal",
            "is_verified_legal_click": False, "tech_pass_verified": False,
            "predicted_lap_gain": None, "handling_cause_proven": False,
            "dependencies": dependencies,
        }
        # Prioritize a supported phase ONLY when the recorded exact track
        # identity matches; otherwise prefer easily isolated trials.
        provisional_click_counter = all(
            x["one_click"]["status"] == "predicted_native_click_counter_unverified"
            for x in changes
        )
        # Prefer an interpretable +1/-1 native click trial over a made-up
        # spring/perch step. This is an *actionability* ranking, never a
        # predicted fastest setup or proof of a handling diagnosis.
        priority = (
            0 if relevant else 1,
            0 if provisional_click_counter else 1,
            0 if grouping == "single_control" else 1,
            family, axle, tuple(x["path"][-1] for x in changes)
        )
        trials.append((priority, trial))
    trials.sort(key=lambda item: item[0])
    return {
        "car_id": "toyota_gr86",
        "track": current_document.get("track"),
        "reference": reference_document.get("setup_name"),
        "current": current_document.get("setup_name"),
        "controls_different": diff["potential_control_changes"],
        "measurements_different": diff["dependent_readout_changes"],
        "trial_count": len(trials),
        "trials": [x[1] for x in trials],
        "unverified_dials": [
            x for x in diff["changes"]
            if x.get("family") in DIAL_FAMILIES],
        "telemetry_identity_confirmed_same_layout": bool(observed_phases),
        "legal_click_sizes_known": False,
        "current_tech_pass_known": False,
        "warnings": [
            "These are REAL exported reference values, NOT a verified legal choice list.",
            "One change group at a time. Spring-rate pairs are one group; no mass edits.",
            "If the car fails tech, do not drive until iRacing validates a legal configuration.",
            "The old and new setups are not linked to recorded SQLite laps.",
            "Historical GR86 physics and ABS/TC availability may differ by ruleset.",
        ],
    }


def trial_plan_report(plan, *, top=10):
    lines = [
        "GR86 EXACT OBSERVED-OPTION TRIALS — NOT VERIFIED LEGAL CLICKS",
        "Current: " + str(plan["current"]) +
        " | Reference: " + str(plan["reference"]),
        "Separate potential changes: " + str(plan["controls_different"]) +
        " | dependent measurements: " + str(plan["measurements_different"]),
        "Ranked isolated experiment groups: " + str(plan["trial_count"]),
    ]
    for i, trial in enumerate(plan["trials"][:top], 1):
        lines.append("")
        lines.append(str(i) + ". " + trial["system"] + " / " + trial["axle"] +
                     " — " + trial["grouping"])
        for change in trial["changes"]:
            lines.append("    " + " / ".join(change["path"]) + ": " +
                         change["current"] + " -> " + change["test"] +
                         " (witnessed baseline alternative)")
            lines.append("    NEXT TEST: " + change["one_click"]["instruction"])
        lines.append("    Why test: " + trial["hypothesis"])
        lines.append("    Status: Proposed click is a provisional experiment, "
                     "not a verified legal option or a handling fix.")
        if trial["phase_evidence"]:
            lines.append("    Same-layout repeated phases: " + ", ".join(trial["phase_evidence"]))
        lines.append("    Check: " + "; ".join(trial["dependencies"][:3]))
    if plan["unverified_dials"]:
        lines.append("")
        lines.append("CHANGED DIALS HELD FOR RULESET REVIEW (not recommended automatically):")
        for item in plan["unverified_dials"]:
            lines.append("  " + " / ".join(item["path"]) + ": " +
                         str(item["after"]) + " -> " + str(item["before"]))
    lines.extend(["", "Important: " + " ".join(plan["warnings"])])
    return "\n".join(lines)
