"""Structured iRacing garage sheet from SDK CarSetup session YAML.

Never create a fake current number. Preserve the units and value text exposed
by iRacing. All numeric changes are blocked until a current-session, car-specific legal
options profile has been independently verified.
"""
import re
from v8_garage_profiles import car_id, field_evidence, fixed_control

TABS = ("TIRES / AERO", "CHASSIS", "DAMPERS", "DRIVETRAIN", "OTHER")
SKIP_LEAVES = {"SetupName", "Notes", "Comment", "FileName", "UpdateCount", "Version"}


def flatten_setup(obj, path=(), depth=0):
    if depth > 9:
        return
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key) in SKIP_LEAVES:
                continue
            yield from flatten_setup(value, path + (str(key),), depth + 1)
    elif isinstance(obj, (list, tuple)):
        # iRacing exports outside/middle/inside tread temperatures and wear
        # as short ordered lists. Preserve these readouts visibly rather
        # than silently dropping their entire garage field.
        if 0 < len(obj) <= 8 and all(
                isinstance(item, (str, int, float, bool)) and item is not None
                for item in obj):
            text = " | ".join(str(item).strip() for item in obj)
            if text and len(text) <= 100:
                yield path, text
    elif isinstance(obj, (str, int, float, bool)) and obj is not None:
        text = str(obj).strip()
        if text and len(text) <= 100:
            yield path, text


def group_for(path):
    p = " ".join(path).lower()
    if any(word in p for word in ("tires", "tyres", "aero", "wing", "pressure", "tirecompound")):
        return "TIRES / AERO"
    if any(word in p for word in ("damper", "shock", "bumpstiff", "reboundstiff", "rebound", "compression")):
        return "DAMPERS"
    if any(word in p for word in ("drivetrain", "brake", "diff", "gear", "fuel", "engine", "finaldrive")):
        return "DRIVETRAIN"
    if any(word in p for word in ("chassis", "suspension", "front", "rear", "ride", "spring",
                                   "camber", "toe", "caster", "arb", "cornerweight", "steering")):
        return "CHASSIS"
    return "OTHER"


def pretty(value):
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(value))
    return spaced.replace("_", " ").strip()


def section_name(path):
    return " / ".join(pretty(part) for part in path[:-1]) or "General"


def rows_from_setup(setup):
    result = {tab: [] for tab in TABS}
    if not isinstance(setup, dict):
        return result
    for path, current in flatten_setup(setup):
        if not path:
            continue
        result[group_for(path)].append({
            "path": path,
            "section": section_name(path),
            "label": pretty(path[-1]),
            "current": current,
            "suggested": current,
            "reason": "",
            "provisional": False,
        })
    return result


# Garage telemetry exposes field values, not whether a control is editable,
# or its permitted legal increments. Never infer one from a displayed number.
# These are investigation candidates, *not* instructions to alter a setting.
MEASUREMENTS = (
    "last", "hotpressure", "temp", "wear", "rideheight", "cornerweight",
    "crossweight", "deflection", "load", "velocity",
)
INVESTIGATIONS = {
    "front anti-roll bar": ("front", ("arb",)),
    "rear anti-roll bar": ("rear", ("arb",)),
    "brake bias": ("any", ("brakebias", "brakebalance", "brakepressurebias")),
    "front grip": ("front", ("spring", "camber", "toe", "arb", "bump", "rebound")),
    "rear traction": ("rear", ("spring", "rebound", "bump", "arb", "toe")),
    "braking stability": ("any", ("brakebias", "brakebalance", "brakepressurebias")),
}

def _candidate(row, finding):
    """A visible SDK value is NOT proof that it can be edited in the garage."""
    name = str(finding.get("setting", "")).strip().lower()
    family, keys = INVESTIGATIONS.get(name, (None, ()))
    if not family:
        return None
    path = tuple(str(p).lower() for p in row.get("path", ()))
    if not path:
        return None
    # Match the leaf (rather than an unrelated parent named 'Brake', etc.).
    leaf = re.sub(r"[^a-z0-9]", "", path[-1])
    if any(bad in leaf for bad in MEASUREMENTS):
        return None
    full = re.sub(r"[^a-z0-9]", "", " ".join(path))
    if family == "front" and "front" not in full and not any(
        x in full for x in ("leftfront", "rightfront", "lf", "rf")
    ):
        return None
    if family == "rear" and "rear" not in full and not any(
        x in full for x in ("leftrear", "rightrear", "lr", "rr")
    ):
        return None
    if row.get("_car") and fixed_control(row["_car"], row["path"]):
        return None
    evidence = field_evidence(row.get("_car"), row["path"]) if row.get("_car") else None
    if evidence and not evidence["family"]:
        return None
    for rank, key in enumerate(keys):
        if key in leaf:
            return rank
    return None


def suggested_rows(setup, findings, mode="Fine Tuning", car=None):
    """Select diagnostic investigations without inventing legal values.

    The iRacing CarSetup SDK exposes current readings but does not validate
    editability, minimum/maximum, or click increments for arbitrary cars.
    Until a control has a separately validated capability profile, an exact
    target must never be generated. This protects both 2014 V8 Supercars.
    """
    groups = rows_from_setup(setup)
    if car is not None and not car_id(car):
        # Unsupported cars show garage readings, but receive no setup advice.
        return groups
    all_rows = [r for items in groups.values() for r in items]
    if car is not None:
        for row in all_rows:
            row["_car"] = car
    for finding in list(findings or [])[:8]:
        candidates = [
            (rank, idx, row)
            for idx, row in enumerate(all_rows)
            if not row["reason"]
            for rank in [_candidate(row, finding)]
            if rank is not None
            and (car is None or field_evidence(car, row["path"])["status"]
                 not in ("unsupported", "measurement_or_unknown", "fixed_non_adjustable"))
        ]
        if not candidates:
            continue
        _, _, row = min(candidates, key=lambda item: (item[0], item[1]))
        row["diagnostic_topic"] = str(finding.get("setting", "")).strip().lower()
        row["suggested"] = "Inspect only — no verified target"
        row["reason"] = (
            "Diagnostic candidate based on " + str(finding.get("signal", "observed behavior"))
            + ". The CarSetup value is not proof this control is adjustable. "
            "Confirm the garage control and its legal choices; no numerical "
            "change is authorized by this analysis."
        )
        row["provisional"] = True
    for row in all_rows:
        row.pop("_car", None)
    return groups


def summarize_sheet(groups):
    count = sum(len(rows) for rows in groups.values())
    suggested = [r for items in groups.values() for r in items if r["reason"]]
    return count, len(suggested)
