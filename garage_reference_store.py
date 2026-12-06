"""Local-only saved GR86 HTML comparison that survives live reconnection.

Previously the app discarded every offline comparison upon entering iRacing,
so the live screen reverted to inspect-only. Persist only observed editable
control readings (NOT complete private setup files, telemetry or notes).

No saved HTML export proves that a legal click, tech pass or handling
improvement exists in the current simulator version.
"""
from collections import defaultdict
import json
import os
from pathlib import Path
import re

from garage_calibration import physically_equal, numeric
from garage_click_guidance import click_plan
from garage_control_catalog import classify_field
from garage_sheet import flatten_setup
from v8_garage_profiles import car_id

MAX_FIELDS = 200
MAX_FILE_BYTES = 300_000
SCHEMA = 1


def _compact(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def _wheel(path):
    text = _compact(" ".join(path[:-1]))
    for part, short in (("leftfront", "LF"), ("rightfront", "RF"),
                        ("leftrear", "LR"), ("rightrear", "RR")):
        if part in text:
            return short
    if "front" in text:
        return "front"
    if "rear" in text:
        return "rear"
    return "center"


def _field_identity(car, path):
    kind = classify_field(car, path)
    if kind["kind"] != "control_candidate" or not kind.get("family"):
        return None
    # Need original leaf to distinguish front ARB size from ARB setting,
    # tire pressures from wear, bump vs rebound, etc.
    family = kind["family"]
    leaf = _compact(path[-1])
    if family == "Tire starting pressure":
        leaf = "startingpressure"
    return (family, _wheel(path), leaf)


def _control_fields(doc):
    result = []
    for path, value in flatten_setup(doc["setup"]):
        if len(result) >= MAX_FIELDS:
            break
        if _field_identity(doc["car"], path) is not None:
            result.append({"path": list(path), "value": str(value)})
    return result


def save_reference_pair(path, first, second):
    if not isinstance(first, dict) or not isinstance(second, dict):
        raise ValueError("Both garage documents are required")
    if (car_id(first.get("car")) != "toyota_gr86" or
            car_id(second.get("car")) != "toyota_gr86"):
        raise ValueError("Both setups must be the Toyota GR86")
    if _compact(first.get("track")) != _compact(second.get("track")):
        raise ValueError("The two exports must be from the same track layout")
    pair = {
        "schema": SCHEMA, "car_id": "toyota_gr86",
        "track": str(second.get("track", ""))[:150],
        "reference_name": str(first.get("setup_name", "baseline"))[:100],
        "modified_name": str(second.get("setup_name", "compared"))[:100],
        "reference": _control_fields(first),
        "modified": _control_fields(second),
        "legal_steps_verified": False,
        "source": "locally_imported_user_garage_exports",
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(pair, indent=2, ensure_ascii=False)+"\n", "utf-8")
    os.replace(tmp, path)
    return pair


def load_reference_pair(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("car_id") != "toyota_gr86":
        return None
    if not all(isinstance(doc.get(k), list) for k in ("reference", "modified")):
        return None
    if (len(doc["reference"]) > MAX_FIELDS or len(doc["modified"]) > MAX_FIELDS):
        return None
    return doc


def _lookup(entries):
    indexed = {}
    for x in entries:
        if not isinstance(x, dict) or not isinstance(x.get("path"), list):
            continue
        key = _field_identity("toyotagr86", x["path"])
        if key:
            indexed[key] = str(x.get("value", ""))
    return indexed


def observed_live_trials(pair, *, car, current_setup, track=None,
                         tech_status="unknown", fixed_session=False):
    """Find live settings matching a known baseline or modified HTML reading.

    Does not infer whether the track/ruleset/physics match, and never
    authorizes the app to send a write command to the simulator.
    """
    if (not isinstance(pair, dict) or pair.get("car_id") != "toyota_gr86"
            or car_id(car) != "toyota_gr86"
            or not isinstance(current_setup, dict)):
        return []
    if tech_status == "failed" or fixed_session:
        return []
    ref, mod = _lookup(pair.get("reference", [])), _lookup(pair.get("modified", []))
    candidates = []
    for path, current in flatten_setup(current_setup):
        key = _field_identity(car, path)
        if key is None or key not in ref or key not in mod:
            continue
        a, b = ref[key], mod[key]
        if physically_equal(a, b):
            continue
        if physically_equal(current, b):
            alternative, origin = a, pair.get("reference_name", "baseline")
        elif physically_equal(current, a):
            alternative, origin = b, pair.get("modified_name", "modified")
        else:
            # Never extrapolate from an unrelated current value. It might be a
            # different sim build, setup configuration or garage selection.
            continue
        instruction = click_plan(car=car, path=path,
                                 current=current, reference=alternative,
                                 clicks=1, tech_status=tech_status,
                                 fixed_session=fixed_session)
        if instruction["status"] not in (
                "predicted_native_click_counter_unverified",
                "one_selection_unknown_value"):
            continue
        candidates.append({
            "path": list(path), "current": current,
            "alternative": alternative, "instruction": instruction,
            "family": key[0], "wheel": key[1],
            "origin_name": origin, "track_of_reference": pair.get("track"),
            "source": "saved_user_gr86_export_pair",
            "not_proven_handling_fix": True,
        })
    # Prefer native click counts that can express a provisional target.
    # This ranks *clarity*, not the correct treatment for a handling fault.
    candidates.sort(key=lambda item: (
        item["instruction"]["target"] is None,
        item["family"], item["path"]))
    # Symmetrical same-value L/R changes represent one axle experiment.
    for c in candidates:
        c["paired_path"] = None
        for d in candidates:
            if c is d or c["family"] != d["family"] or c["wheel"] not in ("LF", "LR"):
                continue
            if d["wheel"] != {"LF":"RF", "LR":"RR"}[c["wheel"]]:
                continue
            if (c["current"] == d["current"]
                    and c["alternative"] == d["alternative"]
                    and _compact(c["path"][-1]) == _compact(d["path"][-1])):
                c["paired_path"] = d["path"]
                break
    return candidates


def trial_text(row):
    instruction = row["instruction"]
    path = " › ".join(row["path"])
    return path + "\n" + instruction["instruction"]
