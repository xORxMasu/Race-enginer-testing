"""Constrained offline builder for legacy 2014 V8 iRacing garage setups.

This is a real setup *candidate planner*, not an iRacing physics simulator:
- Preserve every baseline field verbatim, including measured readouts.
- Numeric changes require exact user-verified current OPEN garage choices.
- Only one legal adjacent step per selected setting; no extrapolated ranges.
- A candidate is a hypothesis, not a proven lap-time improvement.
- Existing iRacing .sto files are NEVER edited or forged.
"""
import argparse
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
import re

from garage_sheet import flatten_setup
from iracing_setup_export import parse_export
from v8_garage_profiles import KNOWN_CARS, car_id, validated_options

GOALS = ("balanced", "stable", "rotation", "traction")
SESSION_TYPES = ("race", "qualifying")

# Conservative setup *hypotheses*, not proof of the specific car's response.
# Numeric directions are applied ONLY to verified current-session control choices.
# Restrict to controls where the direction has a plausible, explicitly stated
# effect and isn't a readout or a car-unknown damper response.
TUNING_RULES = {
    "front_grip": {
        "aliases": ("frontarbarmsetting", "frontarbdiameter"),
        "direction": -1,
        "reason": "Investigate softer front roll resistance for mid-corner front grip; arm indexing can differ by car.",
    },
    "rear_traction": {
        "aliases": ("reararbarmsetting", "reararbdiameter"),
        "direction": -1,
        "reason": "Investigate lower rear roll resistance to support corner-exit traction; confirm real adjustment direction.",
    },
    "braking_stability": {
        "aliases": ("brakepressurebias", "brakebias", "brakebalance"),
        "direction": +1,
        "reason": "A small forward brake-bias trial may reduce rear brake lock tendency, but can increase front lock.",
    },
}
GOAL_PRIORITIES = {
    "balanced": ("front_grip", "rear_traction", "braking_stability"),
    "stable": ("braking_stability", "rear_traction", "front_grip"),
    "rotation": ("front_grip", "rear_traction"),
    "traction": ("rear_traction", "front_grip"),
}

def _normalize(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _side(path):
    parents = _normalize("".join(path[:-1]))
    if "leftfront" in parents or "rightfront" in parents or parents.endswith("front"):
        return "front"
    if "leftrear" in parents or "rightrear" in parents or parents.endswith("rear"):
        return "rear"
    return "unknown"


def _numeric(value):
    """Return comparable scalar and unit, never infer missing units."""
    match = re.fullmatch(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(.*?)\s*", str(value))
    if not match:
        return None
    return float(match.group(1)), _normalize(match.group(2))


def _topic_for(path):
    leaf = _normalize(path[-1])
    side = _side(path)
    if leaf in ("brakepressurebias", "brakebias", "brakebalance"):
        return "braking_stability"
    if leaf in ("arbarmsetting", "arbdiameter", "arb") and side == "front":
        return "front_grip"
    if leaf in ("arbarmsetting", "arbdiameter", "arb") and side == "rear":
        return "rear_traction"
    return None


def _numeric_options(option):
    parsed = [_numeric(x) for x in option.values]
    if any(x is None for x in parsed):
        return None
    units = {x[1] for x in parsed}
    if len(units) != 1:
        return None
    nums = [x[0] for x in parsed]
    if len(set(nums)) != len(nums):
        return None
    return nums


def _safe_direction(topic, path, direction, verified_directions):
    """Avoid assuming higher ARB arm setting means physically stiffer.

    Legal values alone do not verify mapping of arm setting -> wheel rate.
    The option record must explicitly certify 'numeric_increase_stiffens'
    for ARBs, independently of the list's numeric ordering.
    """
    leaf = _normalize(path[-1])
    if "arb" in leaf:
        certified = verified_directions.get(tuple(path))
        if certified not in ("numeric_increase_stiffens", "numeric_increase_softens"):
            return None
        if certified == "numeric_increase_softens":
            return -direction
    return direction


def _find_adjacent(current, option, direction):
    choices = _numeric_options(option)
    if choices is None:
        return None
    current_number = _numeric(current)
    if current_number is None:
        return None
    if any(_numeric(x)[1] != current_number[1] for x in option.values):
        return None
    ordered = sorted(zip(choices, option.values), key=lambda x: x[0])
    for index, (number, value) in enumerate(ordered):
        if number == current_number[0]:
            j = index + direction
            if 0 <= j < len(ordered):
                return ordered[j][1]
            return None
    return None


def _set_path(root, path, value):
    parent = root
    for part in path[:-1]:
        parent = parent[part]
    parent[path[-1]] = value


@dataclass(frozen=True)
class Candidate:
    path: tuple
    old: str
    new: str
    topic: str
    reason: str
    confidence: str = "engineering_hypothesis_not_telemetry_validated"

    def as_dict(self):
        return {
            "path": list(self.path), "current": self.old, "proposed": self.new,
            "topic": self.topic, "reason": self.reason,
            "confidence": self.confidence,
        }


def build_candidate(setup, *, car, track="", goal="balanced",
                    session_type="race", options=(), open_setup=False,
                    verified_directions=None, supported_topics=None):
    """Return a complete baseline-preserving setup and 0/1 controlled trial.

    Without explicit supported_topics (repeatable evidence), ONLY construct the
    baseline and list reviewable controls; do not claim a physical optimization.
    'options' must use the current-session, user-verified provenance contract.
    """
    if not isinstance(setup, dict):
        raise TypeError("Expected iRacing CarSetup mapping")
    if goal not in GOALS or session_type not in SESSION_TYPES:
        raise ValueError("Unknown setup goal or session type")
    ident = car_id(car)
    baseline = deepcopy(setup)
    report = {
        "car": str(car), "car_supported": ident is not None,
        "track": str(track), "goal": goal, "session_type": session_type,
        "baseline": baseline, "candidate_setup": deepcopy(baseline),
        "changes": [], "verified_controls": 0,
        "status": "unsupported_car" if ident is None else "baseline_only",
        "warning": (
            "Candidate is not iRacing-validated; no predicted lap time or generated .sto. "
            "Only manual, verified garage options can authorize changes."
        ),
    }
    if ident is None:
        return report
    legal = validated_options(car, baseline, options, open_setup=open_setup)
    report["verified_controls"] = len(legal)
    if not open_setup:
        report["status"] = "locked_or_unverified_session"
        return report
    if not legal:
        report["status"] = "legal_garage_profile_required"
        return report
    if supported_topics is None:
        report["status"] = "baseline_ready_needs_handling_evidence"
        return report
    topics = {_normalize(x) for x in supported_topics}
    if not topics:
        report["status"] = "baseline_ready_no_confirmed_issue"
        return report
    direction_map = verified_directions or {}
    current = dict(flatten_setup(baseline))
    for priority in GOAL_PRIORITIES[goal]:
        if _normalize(priority) not in topics:
            continue
        for option in legal:
            topic = _topic_for(option.path)
            if topic != priority:
                continue
            direction = _safe_direction(
                topic, option.path, TUNING_RULES[topic]["direction"], direction_map
            )
            if direction is None:
                continue
            target = _find_adjacent(current[option.path], option, direction)
            if target is None:
                continue
            # One change only, compare to actual clean laps before another.
            candidate = Candidate(
                path=option.path, old=current[option.path], new=target,
                topic=topic, reason=TUNING_RULES[topic]["reason"]
            )
            _set_path(report["candidate_setup"], candidate.path, candidate.new)
            report["changes"] = [candidate.as_dict()]
            report["status"] = "one_legal_step_trial_needs_track_validation"
            return report
    report["status"] = "no_directionally_verified_candidate"
    return report


def build_from_export(document, **kwargs):
    return build_candidate(
        document["setup"], car=document["car"],
        track=document.get("track") or "", **kwargs
    )


def load_legal_profile(path):
    """Explicit local JSON opt-in. No profile is fetched or trusted by default."""
    if path is None:
        return {}
    profile = json.loads(Path(path).read_text("utf-8"))
    if not isinstance(profile, dict):
        raise ValueError("Expected JSON object of garage evidence")
    return profile


def current_session_plan(setup, *, car, track, session_num,
                         goal="balanced", session_type="race",
                         profile=None, findings=(), in_garage=False):
    """Use exact car, track and SDK session ID to scope local garage evidence.

    The explicit profile must be captured by the user in the SAME current
    garage session. It is never populated automatically from setup readouts.
    """
    profile = profile if isinstance(profile, dict) else {}
    matched = (
        car_id(car) is not None
        and profile.get("car_id") == car_id(car)
        and _normalize(profile.get("track")) == _normalize(track)
        and profile.get("session_num") == session_num
        and profile.get("verified_current_session") is True
        and profile.get("session_open") is True
        and in_garage
    )
    choices = profile.get("options", []) if matched else ()
    verified_directions = {
        tuple(item["path"]): item.get("stiffness_direction")
        for item in choices
        if isinstance(item, dict) and isinstance(item.get("path"), list)
    }
    # Assessment logic is the gate for recurring clean-lap observations.
    from setup_assessment import rank_investigations
    ranked = rank_investigations(findings, car=car)
    topics = {
        {"front grip": "front_grip",
         "rear traction": "rear_traction",
         "braking stability": "braking_stability"}.get(
             str(item.get("setting", "")).lower()
         )
        for item in ranked
    }
    topics.discard(None)
    result = build_candidate(
        setup, car=car, track=track, goal=goal,
        session_type=session_type, options=choices, open_setup=matched,
        verified_directions=verified_directions, supported_topics=topics,
    )
    result["live_profile_matched"] = matched
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a baseline-preserving offline V8 setup trial plan."
    )
    parser.add_argument("garage_html", help="iRacing garage Export .htm")
    parser.add_argument("--legal-profile", help="Current OPEN garage-verified JSON")
    parser.add_argument("--goal", choices=GOALS, default="balanced")
    parser.add_argument("--session", choices=SESSION_TYPES, default="race")
    parser.add_argument(
        "--handling", action="append",
        choices=tuple(TUNING_RULES), help="Confirmed handling topic, repeatable"
    )
    parser.add_argument("--output", help="Output JSON file (stdout by default)")
    args = parser.parse_args(argv)
    doc = parse_export(Path(args.garage_html).read_bytes())
    profile = load_legal_profile(args.legal_profile)
    identity = car_id(doc["car"])
    # The local verified profile must be bound to the SAME exact car and track.
    matched = (
        identity is not None
        and profile.get("car_id") == identity
        and _normalize(profile.get("track")) == _normalize(doc.get("track"))
        and profile.get("session_open") is True
        and profile.get("verified_current_session") is True
    )
    options = profile.get("options", []) if matched else []
    directions = {}
    for o in options:
        if isinstance(o, dict):
            directions[tuple(o.get("path") or ())] = o.get("stiffness_direction")
    result = build_from_export(
        doc, goal=args.goal, session_type=args.session,
        options=options, open_setup=matched,
        verified_directions=directions,
        supported_topics=args.handling,
    )
    public = {k: v for k, v in result.items() if k != "baseline"}
    public["source_setup_name"] = doc.get("setup_name")
    out = json.dumps(public, indent=2)
    if args.output:
        Path(args.output).write_text(out + "\n", "utf-8")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
