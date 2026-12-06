"""Car-aware garage-control catalog and review-template generation.

A garage HTML export is a snapshot, NOT a list of editable controls or legal
ranges. This module separates observations from plausible adjustments, records
evidence provenance, and exports a review checklist without granting authority
to make unsupported numerical changes.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re

from garage_sheet import flatten_setup
from v8_garage_profiles import KNOWN_CARS, car_id, field_evidence, fixed_control

SCHEMA = 1

# Readouts must never be treated as independent editable garage parameters.
# Match the complete leaf name rather than substring 'pressure' or 'spring'.
READOUT_LEAVES = {
    "lastpressure", "lasthotpressure", "lastcoldpressure",
    "lasttempsomi", "lasttempsimo", "lasttemps", "lasttemp",
    "lastwear", "lastwearomi", "lastwearimo",
    "shockdeflection", "shockdeflectionlimit",
    "rideheight", "staticrideheight", "dynamicrideheight",
    "crossweight", "cornerweight", "cornerweightpercent",
    "cambermeasured", "toemeasured", "temperature", "velocity",
    "suspensiontravel", "shockvelocity", "tireload",
    "fenderheight", "noseweight", "treadremaining",
}
READOUT_PREFIXES = ("last",)
READOUT_SUFFIXES = ("measured", "actual", "reading", "deflection", "limit", "velocity")

# Families are catalogued for reference, NOT universal compatibility evidence.
# Different cars and specific sessions may have different controls.
CONTROL_FAMILIES = {
    "Tire type": ("tiretype",),
    "Tire starting pressure": ("coldpressure", "startingpressure", "coldinflationpressure"),
    "Spring rate": ("springrate", "springstiffness"),
    "Spring perch": ("springperchoffset", "perchoffset"),
    "Damper compression": ("lscompdamping", "hscompdamping", "bumpdamping", "bumpstiffness"),
    "Damper rebound": ("lsrbddamping", "hsrbddamping", "rebounddamping", "reboundstiffness"),
    "Anti-roll bar": ("arbarmsetting", "arbdiameter", "arbpreload", "arb", "antirollbar", "arbsetting", "arbsize"),
    "Bump rubber length": ("bumprubberlength",),
    "Toe": ("toe", "toein", "toeout"),
    "Camber": ("camber",),
    "Caster": ("caster",),
    "Brake bias": ("brakepressurebias", "brakebias", "brakebalance"),
    "Brake pads": ("brakepads",),
    "ABS setting": ("abssetting",),
    "Traction control setting": ("tcsetting",),
    "Wing": ("wingsetting", "wingangle", "rearwing"),
    "Differential": ("diffpreload", "differentialpreload"),
    "Gear selection": ("dropgear", "gearpair", "dropgeararatio", "dropgearbratio"),
    "Damper length": ("damperlength", "shocklength"),
    "Bump stop gap": ("bumpstopgap", "bumprubbergap"),
    "Roll center": ("rollcenter",),
    "Fuel level": ("fuellevel",),
}
ALIASES = {alias: name for name, aliases in CONTROL_FAMILIES.items() for alias in aliases}

# These are review hints only; no mechanical relationship or legal rule is
# inferred from these field names alone.
REVIEW_HINTS = {
    "Spring rate": ["Review linked perch, ride-height, bump-stop and corner-weight readouts after editing"],
    "Spring perch": ["Review static ride height and crossweight after editing; verify that the current setup passes tech"],
    "Bump rubber length": ["Check bump-stop engagement and ride height; never infer a legal minimum/maximum from one export"],
    "Anti-roll bar": ["Confirm actual bar arm/index mapping before interpreting softer vs stiffer"],
    "Damper compression": ["Verify click direction and whether high/low speed circuits interact"],
    "Damper rebound": ["Verify click direction and whether high/low speed circuits interact"],
    "Brake bias": ["Confirm whether higher number means more front brake bias"],
    "Wing": ["Check aerodynamic balance and any ride-height or drag tradeoffs"],
    "Gear selection": ["Check gear pair and final drive dependencies"],
    "ABS setting": ["In-car dial, may be ruleset-locked; observed value is not proof of editability"],
    "Traction control setting": ["In-car dial, may be ruleset-locked; 0 is a displayed setting, not proof of TC behavior"],
    "Tire type": ["Tire selection can be ruleset-dependent; snapshot is not a full compound list"],
}


def _key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def classify_field(car, path):
    """Return non-actionable classification and confidence for a garage path."""
    if not path:
        return {"kind": "unknown", "family": None, "evidence": "missing_path"}
    leaf = _key(path[-1])
    if (leaf in READOUT_LEAVES or leaf.startswith(READOUT_PREFIXES)
            or leaf.endswith(READOUT_SUFFIXES)):
        return {"kind": "readout", "family": None,
                "evidence": "readout_name_not_editable"}
    if car_id(car) is None:
        return {"kind": "unsupported_car", "family": None,
                "evidence": "unknown_vehicle"}
    locked = fixed_control(car, path)
    if locked:
        return {"kind": "fixed_control", "family": "Brake bias",
                "evidence": locked["reason"]}
    family = ALIASES.get(leaf)
    if family:
        historical = field_evidence(car, path)
        return {"kind": "control_candidate", "family": family,
                "evidence": historical["status"]}
    return {"kind": "unknown", "family": None,
            "evidence": "no_verified_control_definition"}


def catalog_setup(setup, *, car, track="", setup_name=""):
    """Categorize every export field; preserve full paths, text and units."""
    if not isinstance(setup, dict):
        raise TypeError("Expected garage setup mapping")
    fields = []
    for path, text in flatten_setup(setup):
        desc = classify_field(car, path)
        fields.append({
            "path": list(path), "value": text,
            "kind": desc["kind"], "family": desc["family"],
            "evidence": desc["evidence"],
            "review_hints": (
                ["FIXED: GR86 brake bias is locked at 50%; never recommend a change."]
                if desc["kind"] == "fixed_control" else
                list(REVIEW_HINTS.get(desc["family"], ()))
            ),
            "editable": False if desc["kind"] == "fixed_control" else None,
            "fixed_value": "50%" if desc["kind"] == "fixed_control" else None,
            "legal_choices_verified": False,
        })
    counts = Counter(x["kind"] for x in fields)
    return {
        "schema": SCHEMA, "car": car, "car_id": car_id(car),
        "track": track, "setup_name": setup_name,
        "fields": fields, "field_count": len(fields),
        "control_candidates": counts["control_candidate"],
        "readouts": counts["readout"],
        "fixed_controls": counts["fixed_control"],
        "unknown_fields": counts["unknown"] + counts["unsupported_car"],
        "legal_controls_confirmed": 0,
        "note": ("Values are from an exported snapshot, not the legal option list. "
                 "Fixed controls are non-adjustable; no other automatic adjustability "
                 "or tuning directions are certified."),
    }


def draft_legal_profile(catalog):
    """Generate a safe, explicit review draft; NEVER premark it verified.

    This is an offline checklist that can be filled against an actual open
    iRacing garage later. The current value is NOT duplicated into a guessed
    list of legal options.
    """
    if not isinstance(catalog, dict) or catalog.get("schema") != SCHEMA:
        raise ValueError("Unrecognized catalog format")
    choices = []
    for field in catalog.get("fields", ()):
        if field.get("kind") != "control_candidate":
            continue
        choices.append({
            "path": deepcopy(field["path"]),
            "observed_value": field["value"],
            "family": field["family"],
            "values": [],
            "origin": "unverified_export_draft",
            "stiffness_direction": None,
            "review_hints": deepcopy(field.get("review_hints", [])),
        })
    return {
        "schema": SCHEMA, "car_id": catalog.get("car_id"),
        "track": catalog.get("track"),
        "session_num": None, "session_open": False,
        "verified_current_session": False,
        "options": choices,
        "warning": ("REVIEW TEMPLATE ONLY. Empty selectable values, unknown click "
                    "directions, and no verified current iRacing session. "
                    "This file cannot authorize numeric setup recommendations."),
    }


def compare_export_catalogs(baseline, other):
    """Report observed differences across exports without calling them legal steps."""
    if baseline.get("car_id") != other.get("car_id") or not baseline.get("car_id"):
        raise ValueError("Cannot compare garage exports from different/unknown cars")
    before = {tuple(x["path"]): x for x in baseline["fields"]}
    after = {tuple(x["path"]): x for x in other["fields"]}
    differences = []
    for path in sorted(before.keys() | after.keys()):
        old = before.get(path)
        new = after.get(path)
        if old is None or new is None or old["value"] != new["value"]:
            differences.append({
                "path": list(path),
                "before": old["value"] if old else None,
                "after": new["value"] if new else None,
                "kind": (new or old)["kind"],
                "family": (new or old).get("family"),
                "reason": (
                    "Dependent or post-run readout, not an independently editable setup adjustment."
                    if (new or old)["kind"] == "readout" else
                    "Observed control/dial difference; not proof of a legal click, direction or handling cause."
                    if (new or old)["kind"] == "control_candidate" else
                    "Observed fixed-control conflict; verify setup identity."
                    if (new or old)["kind"] == "fixed_control" else
                    "Unknown field; editability and legal options unverified."
                ),
            })
    change_counts = Counter(item["kind"] for item in differences)
    return {
        "car_id": baseline["car_id"],
        "same_track": _key(baseline.get("track")) == _key(other.get("track")),
        "changes": differences,
        "change_counts": dict(change_counts),
        "potential_control_changes": change_counts["control_candidate"],
        "dependent_readout_changes": change_counts["readout"],
        "legal_increment_inferred": False,
        "tech_legal_verified": False,
        "warnings": (
            ["Ride heights are readouts, not direct editable controls. "
             "Spring or perch changes can change ride height and tech legality; "
             "no tech pass or limit follows from these snapshots."]
            if any(x["path"][-1].lower() == "rideheight" for x in differences)
            else []
        ),
        "note": "Two different observed values do NOT establish legal range, step or causality.",
    }


def export_catalog_bundle(document, target, *, engineering_preview=None):
    """Write local JSON audit + review draft. Never include telemetry or credentials."""
    if not isinstance(document, dict) or not isinstance(document.get("setup"), dict):
        raise ValueError("No valid imported garage export")
    target = Path(target)
    catalog = catalog_setup(
        document["setup"], car=document.get("car"), track=document.get("track", ""),
        setup_name=document.get("setup_name", ""),
    )
    from setup_engineering import what_if_trials
    bundle = {
        "schema": SCHEMA, "catalog": catalog,
        "review_draft": draft_legal_profile(catalog),
        "engineering_preview": (
            engineering_preview if isinstance(engineering_preview, dict)
            else what_if_trials(
                document["setup"], car=document.get("car"),
                track=document.get("track", ""), profile=None,
            )
        ),
    }
    target.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return bundle
