"""Structured iRacing garage sheet from SDK CarSetup session YAML.

Never create a fake current number. Preserve the units and value text exposed
by iRacing. Numeric proposals are conservative experiments, not guaranteed
legal steps; all other proposed controls use readable directional guidance.
"""
import re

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


def _field_is(path, *pieces):
    compact = re.sub(r"[^a-z0-9]", "", " ".join(path).lower())
    return any(re.sub(r"[^a-z0-9]", "", part.lower()) in compact for part in pieces)


def _integer_click(value):
    """Only a bare integral count may support a +/-1 trial.

    Length, stiffness or physical ARB values do not define the allowed step.
    Even with an integer, the direction that softens the bar is not guaranteed.
    """
    match = re.fullmatch(r"\s*(\d{1,3})\s*", str(value))
    return int(match.group(1)) if match else None


def _numerical_proposal(row, finding, mode="Fine Tuning"):
    setting = str(finding.get("setting", "")).lower()
    signal = str(finding.get("signal", "")).lower()
    path = row["path"]

    if setting in ("rear anti-roll bar", "front anti-roll bar"):
        end = "rear" if setting.startswith("rear") else "front"
        if not (_field_is(path, "arb", "antiroll") and _field_is(path, end)):
            return None
        value = _integer_click(row["current"])
        if value is not None and value > 0:
            # A count is not a validated legal garage click scale. Propose a
            # visibly provisional experiment, never infer softer from lower.
            strong = finding.get("votes", 0) >= 3 and finding.get("laps", 0) >= 3
            delta = min(value, 2 if mode == "Build Setup" and strong else 1)
            return (
                str(value - delta),
                f"Provisional {delta}-count decrease TEST; verify legal steps, "
                "direction and range in this car's garage. Not guaranteed softer."
            )
        return ("Check softer option", "Current value is not a numbered click or valid step is unknown.")

    if setting == "brake bias" and _field_is(path, "brakebias", "brakebalance", "brakepressurebias"):
        match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*%\s*", row["current"])
        if match and "braking" in signal:
            current = float(match.group(1))
            strong = finding.get("votes", 0) >= 3 and finding.get("laps", 0) >= 3
            delta = 0.3 if mode == "Build Setup" and strong else 0.1
            proposed = current + delta
            if 0 <= proposed <= 100:
                return (
                    f"{proposed:.1f}%",
                    f"Provisional +{delta:.1f} percentage-point test; confirm allowed garage step and direction."
                )
        return ("Verify available step", "Brake bias value or legal step unavailable.")

    # No invented numeric target for a continuous setting with unknown legal range.
    return None


def suggested_rows(setup, findings, mode="Fine Tuning"):
    groups = rows_from_setup(setup)
    # Display only the highest-ranked experiment per actual garage field.
    # New current CarSetup values automatically become the starting point.
    for finding in list(findings or [])[:8]:
        for group in groups.values():
            for row in group:
                if row["reason"]:
                    continue
                proposal = _numerical_proposal(row, finding, mode=mode)
                if proposal:
                    row["suggested"], row["reason"] = proposal
                    row["provisional"] = True
    return groups


def summarize_sheet(groups):
    count = sum(len(rows) for rows in groups.values())
    suggested = [r for items in groups.values() for r in items if r["reason"]]
    return count, len(suggested)
