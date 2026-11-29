"""Structured iRacing garage sheet from SDK CarSetup session YAML.

Never create a fake current number. Preserve the units and value text exposed
by iRacing. Numeric proposals are conservative experiments, not guaranteed
legal steps; all other proposed controls use readable directional guidance.
"""
import re

TABS = ("TIRES / AERO", "CHASSIS", "DAMPERS", "DRIVETRAIN", "OTHER")
SKIP_LEAVES = {"SetupName", "Notes", "Comment", "FileName"}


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


def suggested_rows(setup, findings):
    groups = rows_from_setup(setup)
    # A setup test is proposed only where a matching real CarSetup field exists.
    # Exact garage steps vary by vehicle. Only brake bias with percent units gets
    # a provisional numerical trial target. ARB values use a directional message.
    candidates = list(findings or [])
    for finding in candidates[:5]:
        wanted = str(finding.get("setting", "")).lower()
        signal = str(finding.get("signal", "")).lower()
        for group in groups.values():
            for row in group:
                path = " ".join(row["path"]).lower()
                if row["reason"]:
                    continue
                if wanted == "brake bias" and any(x in path for x in ("brakebias", "brakepressurebias", "brakebalance")):
                    m = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*%\s*", row["current"])
                    if m and ("during braking" in signal):
                        value = float(m.group(1))
                        trial = round(value + 0.1, 2)
                        if 0 <= trial <= 100:
                            row["suggested"] = f"{trial:g}%"
                            row["reason"] = "Provisional +0.1 percentage-point brake bias test; verify garage step."
                            row["provisional"] = True
                elif wanted == "rear anti-roll bar" and ("rear" in path and
                      any(token in path for token in ("arb", "antiroll", "anti-roll"))):
                    row["suggested"] = "1 available step softer"
                    row["reason"] = "Exact numeric step/ordering not exposed by SDK."
                    row["provisional"] = True
    return groups


def summarize_sheet(groups):
    count = sum(len(rows) for rows in groups.values())
    suggested = [r for items in groups.values() for r in items if r["reason"]]
    return count, len(suggested)
