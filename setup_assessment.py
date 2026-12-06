"""Evidence-gated, multi-area setup assessment for supported cars.

This is NOT Coach Dave's proprietary tuning algorithm. Public Setup IQ docs
describe a workflow with several suggestions, manual garage edits and iterative
testing. This module provides a conservative analogue: several *diagnostic*
topics can be shown, but no numeric changes are invented.
"""
from copy import deepcopy
from v8_garage_profiles import car_id

MIN_CLEAN_CORNER_LAPS = 3
MAX_TOPICS = 5
SUPPORTED_TOPICS = {
    "front grip": "Front",
    "rear traction": "Rear",
    "braking stability": "Drivetrain",
    "front anti-roll bar": "Front",
    "rear anti-roll bar": "Rear",
    "brake bias": "Drivetrain",
}

def rank_investigations(findings, *, car, limit=MAX_TOPICS):
    """Return distinct, repeatable telemetry observations; never handling proof.

    The analyzer reports a count of clean corner-observation laps per
    finding. Laps absent or fewer than three are NOT sufficient for a setup
    investigation, even when a steering event repeats.
    """
    if not car_id(car):
        return []
    max_count = max(0, min(MAX_TOPICS, int(limit)))
    if max_count == 0:
        return []
    eligible = []
    seen = set()
    for finding in list(findings or []):
        if not isinstance(finding, dict):
            continue
        topic = str(finding.get("setting", "")).strip().lower()
        if topic not in SUPPORTED_TOPICS or topic in seen:
            continue
        if car_id(car) == "toyota_gr86" and topic == "brake bias":
            continue
        try:
            laps = int(finding.get("laps", 0))
            votes = int(finding.get("votes", 0))
        except (ValueError, TypeError):
            continue
        if laps < MIN_CLEAN_CORNER_LAPS or votes < 2 or votes > laps:
            continue
        seen.add(topic)
        candidate = deepcopy(finding)
        candidate["assessment"] = "repeatable observation — cause unconfirmed"
        eligible.append(candidate)
        if len(eligible) >= max_count:
            break
    return eligible


def review_summary(findings, *, car):
    """Human-readable safety state without numerical time/handling promises."""
    topics = rank_investigations(findings, car=car)
    if not car_id(car):
        return "Unsupported car: setup assessment unavailable."
    if not topics:
        return "Need at least 3 clean laps showing repeatable observations."
    return (
        f"{len(topics)} distinct investigation(s) from clean-lap evidence. "
        "No verified numeric garage adjustment; compare one legal change at a time."
    )
