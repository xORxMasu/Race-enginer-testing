"""Offline, physics-informed garage engineering for legacy 2014 V8 Supercars.

The calculated outputs are spring/wheel-rate metrics, not an iRacing vehicle
simulation. No car mass, lever ratio, ARB stiffness, lap time or garage limit is
invented. Optional dimensions must be supplied with an explicit source.
A recorded verified options list may drive OFFLINE WHAT-IF PREVIEWS only;
nothing here writes .sto files or authorizes a garage edit.
"""
from copy import deepcopy
import json
import math
from pathlib import Path
import re

from garage_sheet import flatten_setup
from offline_setup_builder import GOALS, _find_adjacent, _numeric
from v8_garage_profiles import car_id, validated_options

LBF_IN_TO_N_M = 4.4482216152605 / 0.0254
N_MM_TO_N_M = 1000.0
# This is the damper/spring displacement divided by wheel displacement.
PARAMETER_BOUNDS = {
    "sprung_mass_kg": (350.0, 2800.0),
    "front_sprung_fraction": (0.25, 0.75),
    "front_motion_ratio": (0.15, 1.50),
    "rear_motion_ratio": (0.15, 1.50),
    "front_track_m": (1.0, 2.5),
    "rear_track_m": (1.0, 2.5),
    "wheelbase_m": (1.5, 4.0),
    "cg_height_m": (0.15, 1.25),
}
SPRING_SECTIONS = ("LeftFront", "RightFront", "LeftRear", "RightRear")
SPRING_AXLES = {
    "front": ("LeftFront", "RightFront"),
    "rear": ("LeftRear", "RightRear"),
}

# Qualitative engineering response hypotheses. Not car-calibrated sensitivities.
# Zero made-up lap time gains and zero invented performance "confidence %".
TUNING_TOPICS = {
    "front_grip": ("front_arb", -1,
                   "Lower front roll resistance can be a front-grip experiment, "
                   "but may change platform support and transient balance."),
    "rear_traction": ("rear_arb", -1,
                      "Lower rear roll resistance can be a traction experiment, "
                      "subject to tire load and driver inputs."),
    "braking_stability": ("brake_bias", +1,
                          "Moving brake bias forward may reduce rear lock tendency "
                          "but may increase front lock and braking distance."),
    "rotation": ("rear_arb", +1,
                 "Greater rear roll resistance can increase rotation tendency, "
                 "but may reduce rear traction."),
}
GOAL_ORDER = {
    "balanced": ("front_grip", "rear_traction", "braking_stability"),
    "stable": ("braking_stability", "rear_traction", "front_grip"),
    "rotation": ("rotation", "front_grip"),
    "traction": ("rear_traction", "front_grip", "braking_stability"),
}

REVIEW_DEPENDENCIES = {
    "springs": (
        "After changing paired spring rates, recheck spring perches, static "
        "ride heights, corner weights, bump-stop engagement and tech legality.",
    ),
    "front_arb": (
        "Confirm arm index to effective stiffness mapping; inspect preload "
        "and crossweight before interpreting the direction.",
    ),
    "rear_arb": (
        "Confirm rear arm index to effective stiffness mapping; inspect "
        "preload, crossweight, and traction after the change.",
    ),
    "brake_bias": (
        "Verify increasing the displayed value increases FRONT brake share; "
        "check front and rear lockups under matched braking.",
    ),
}


def _key(x):
    return re.sub(r"[^a-z0-9]", "", str(x).lower())


def parse_spring_n_m(value):
    """Convert strictly recognized spring rate units; reject all other text."""
    m = re.fullmatch(
        r"\s*([+]?(?:\d+(?:\.\d*)?|\.\d+))\s*"
        r"(lb/in|lbs/in|lbf/in|n/mm|n/m)\s*",
        str(value), flags=re.IGNORECASE,
    )
    if not m:
        return None
    amount = float(m.group(1))
    if not math.isfinite(amount) or amount <= 0:
        return None
    units = m.group(2).lower()
    return amount * (
        LBF_IN_TO_N_M if units in ("lb/in", "lbs/in", "lbf/in")
        else N_MM_TO_N_M if units == "n/mm" else 1.0
    )


def _spring_paths(setup):
    """Collect only explicit corner spring rate readings, not guessed sides."""
    result = {}
    for path, value in flatten_setup(setup):
        if len(path) < 2 or _key(path[-1]) not in ("springrate", "springstiffness"):
            continue
        parents = [_key(x) for x in path[:-1]]
        for section in SPRING_SECTIONS:
            if _key(section) in parents:
                result[section] = {
                    "path": path,
                    "display": value,
                    "n_per_m": parse_spring_n_m(value),
                }
                break
    return result


def validate_vehicle_parameters(values):
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError("Vehicle parameters must be a mapping")
    clean = {}
    for key, value in values.items():
        if key == "source":
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Vehicle parameter source is required when supplied")
            clean[key] = value.strip()
            continue
        if key not in PARAMETER_BOUNDS:
            raise ValueError("Unknown vehicle parameter: " + str(key))
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Invalid numeric vehicle parameter: " + key)
        x = float(value)
        low, high = PARAMETER_BOUNDS[key]
        if not math.isfinite(x) or x < low or x > high:
            raise ValueError("Vehicle parameter out of plausible bounds: " + key)
        clean[key] = x
    if any(k != "source" for k in clean) and not clean.get("source"):
        raise ValueError("Physical parameters require an explicit provenance source")
    return clean


def engineering_metrics(setup, vehicle_parameters=None):
    """Calculate ratios and conditional engineering physics with uncertainty.

    Spring-frequency approximation: f=(1/2pi)*sqrt(K_wheel/m_sprung_corner).
    Wheel rate K_wheel=K_spring*(spring travel / wheel travel)^2.
    Roll stiffness here is the SPRING-ONLY contribution; no tire, ARB,
    bump-stop, motion-ratio variation, geometry or aero coupling is included.
    """
    if not isinstance(setup, dict):
        raise TypeError("Expected CarSetup dict")
    params = validate_vehicle_parameters(vehicle_parameters)
    fields = _spring_paths(setup)
    report = {
        "spring_corners": {
            corner: {"path": list(item["path"]), "display": item["display"],
                     "n_per_m": (round(item["n_per_m"], 1)
                                 if item["n_per_m"] is not None else None)}
            for corner, item in fields.items()
        },
        "spring_rate_share_front_pct": None,
        "theoretical_spring_sensitivity": {},
        "spring_balance_basis": "raw spring-rate ratio, not wheel or roll stiffness",
        "ride_frequency_hz": {},
        "spring_only_roll_stiffness_nm_per_rad": {},
        "spring_only_roll_front_share_pct": None,
        "front_normal_load_fraction_at_1g_braking": None,
        "missing_inputs": [],
        "assumptions": [
            "No complete iRacing vehicle dynamics or lap time prediction.",
            "Spring rate alone is not wheel rate; effective wheel rate depends on motion ratio.",
            "Ride frequency ignores tire compliance, bumps, bump stops, aero and nonlinearity.",
        ],
        "parameter_source": params.get("source"),
    }
    averages = {}
    for axle, sides in SPRING_AXLES.items():
        two = [fields.get(side, {}).get("n_per_m") for side in sides]
        if len(two) == 2 and all(value is not None for value in two):
            averages[axle] = sum(two) / 2
    if len(averages) == 2:
        report["spring_rate_share_front_pct"] = round(
            100 * averages["front"] / (averages["front"] + averages["rear"]), 2
        )
        # This varies ONLY one axle's effective spring rate in an abstract
        # linear model, not an iRacing-selectable number or a grip prediction.
        for axle in ("front", "rear"):
            for factor in (0.95, 1.05):
                changed = dict(averages)
                changed[axle] *= factor
                name = axle + ("_minus_5pct" if factor < 1 else "_plus_5pct")
                report["theoretical_spring_sensitivity"][name] = {
                    "front_raw_rate_share_pct": round(
                        100 * changed["front"] /
                        (changed["front"] + changed["rear"]), 2
                    ),
                    "changed_axle_linear_ride_frequency_delta_pct": round(
                        100 * (math.sqrt(factor) - 1), 2
                    ),
                    "known_legal_garage_setting": False,
                    "predicted_lap_time_s": None,
                }

    wheel_rates = {}
    for axle in ("front", "rear"):
        ratio_key = axle + "_motion_ratio"
        if axle in averages and ratio_key in params:
            wheel_rates[axle] = averages[axle] * params[ratio_key] ** 2
        elif axle in averages:
            report["missing_inputs"].append(ratio_key)
        else:
            report["missing_inputs"].append(axle + "_left_and_right_spring_rates")

    for axle in ("front", "rear"):
        weight_fraction = params.get("front_sprung_fraction")
        mass = params.get("sprung_mass_kg")
        if axle in wheel_rates and mass is not None and weight_fraction is not None:
            fraction = weight_fraction if axle == "front" else (1.0 - weight_fraction)
            mass_per_corner = mass * fraction / 2.0
            frequency = math.sqrt(wheel_rates[axle] / mass_per_corner) / (2 * math.pi)
            report["ride_frequency_hz"][axle] = round(frequency, 3)
        elif axle in wheel_rates:
            report["missing_inputs"].extend([
                key for key in ("sprung_mass_kg", "front_sprung_fraction")
                if key not in params
            ])
        if axle in wheel_rates and (axle + "_track_m") in params:
            # Two equal independent springs, +/- track/2 wheel movement in roll.
            spring_roll = wheel_rates[axle] * params[axle + "_track_m"] ** 2 / 2.0
            report["spring_only_roll_stiffness_nm_per_rad"][axle] = round(
                spring_roll, 1
            )
        elif axle in wheel_rates:
            report["missing_inputs"].append(axle + "_track_m")
    roll = report["spring_only_roll_stiffness_nm_per_rad"]
    if "front" in roll and "rear" in roll:
        report["spring_only_roll_front_share_pct"] = round(
            100.0 * roll["front"] / (roll["front"] + roll["rear"]), 2
        )
    if all(k in params for k in (
        "front_sprung_fraction", "cg_height_m", "wheelbase_m"
    )):
        # At exactly 1g deceleration; quasi-static load transfer, not ideal
        # brake torque bias or a prediction of tire lockup.
        value = params["front_sprung_fraction"] + (
            params["cg_height_m"] / params["wheelbase_m"]
        )
        if 0 < value < 1:
            report["front_normal_load_fraction_at_1g_braking"] = round(
                value, 3
            )
    else:
        report["missing_inputs"].extend([
            k for k in ("front_sprung_fraction", "cg_height_m", "wheelbase_m")
            if k not in params
        ])
    # Show the complete known parameter prerequisites even when other
    # prerequisites are absent; never imply unsupported physics was computed.
    for needed in ("sprung_mass_kg", "front_sprung_fraction",
                   "front_motion_ratio", "rear_motion_ratio",
                   "front_track_m", "rear_track_m",
                   "wheelbase_m", "cg_height_m"):
        if needed not in params:
            report["missing_inputs"].append(needed)
    report["missing_inputs"] = sorted(set(report["missing_inputs"]))
    return report


def _family(path):
    """Only trusted, explicitly understood field names may be optimized."""
    if not path:
        return None
    leaf = _key(path[-1])
    parents = [_key(part) for part in path[:-1]]
    # On a brake field, its placement within the frontend is not an axle.
    if leaf in ("brakepressurebias", "brakebias", "brakebalance"):
        return "brake_bias"
    front = any(x in ("front", "leftfront", "rightfront") for x in parents)
    rear = any(x in ("rear", "leftrear", "rightrear") for x in parents)
    if leaf in ("arbarmsetting", "arbdiameter", "arb"):
        return "front_arb" if front and not rear else "rear_arb" if rear and not front else None
    if leaf in ("springrate", "springstiffness"):
        return "front_spring" if front and not rear else "rear_spring" if rear and not front else None
    return None


def _mapping_for(profile, path, field_family):
    choices = profile.get("options", ()) if isinstance(profile, dict) else ()
    for entry in choices:
        if not isinstance(entry, dict) or tuple(entry.get("path") or ()) != tuple(path):
            continue
        if field_family in ("front_arb", "rear_arb"):
            mapping = entry.get("stiffness_direction")
            if mapping not in (
                "numeric_increase_stiffens", "numeric_increase_softens"
            ):
                return None
            return 1 if mapping == "numeric_increase_stiffens" else -1
        if field_family == "brake_bias":
            mapping = entry.get("bias_direction")
            if mapping not in (
                "numeric_increase_front", "numeric_increase_rear"
            ):
                return None
            return 1 if mapping == "numeric_increase_front" else -1
        if field_family in ("front_spring", "rear_spring"):
            # Physical spring rate direction is defined by the units,
            # not a knob direction; reject unparseable/non-rate fields.
            return 1
    return None


def _profile_options(setup, car, track, profile):
    """Use individually attested old option lists for OFFLINE REVIEW ONLY."""
    if not isinstance(profile, dict) or car_id(car) is None:
        return (), "no_recorded_verified_garage_profile"
    if profile.get("car_id") != car_id(car) or _key(profile.get("track")) != _key(track):
        return (), "profile_car_or_track_mismatch"
    # A stored options profile is provenance, never proof the same options
    # remain legal in the current iRacing build or a different session.
    if profile.get("verified_current_session") is not True or profile.get("session_open") is not True:
        return (), "profile_not_confirmed_as_open_garage_capture"
    opts = validated_options(car, setup, profile.get("options", ()), open_setup=True)
    return opts, "historic_verified_record_for_offline_preview_recheck_on_track"


def _base_trial(path, current, target, family, topic, rationale):
    return {
        "family": family, "topic": topic, "changes": [{
            "path": list(path), "current": str(current), "proposed": str(target),
        }],
        "hypothesis": rationale,
        "review": list(REVIEW_DEPENDENCIES.get(family, ())),
        "status": "OFFLINE WHAT-IF ONLY — re-verify iRacing garage and lap-test",
        "estimated_lap_gain_s": None,
        "validated_handling_gain": False,
    }


def what_if_trials(setup, *, car, track, profile=None,
                   goal="balanced", handling_topics=(),
                   vehicle_parameters=None):
    """Enumerate and rank independent legal-adjacent WHAT-IF trials.

    No setup is changed. No full multi-setting plan is claimed to be fast.
    A manual saved historical options profile can be used without driving,
    but the current garage remains unverified, even if that profile was valid
    when recorded. An empty profile returns empty proposals, not fake values.
    """
    if goal not in GOALS:
        raise ValueError("Unknown setup goal")
    baseline = engineering_metrics(setup, vehicle_parameters)
    legal, profile_state = _profile_options(setup, car, track, profile)
    out = {
        "car": str(car), "car_supported": car_id(car) is not None,
        "track": str(track), "goal": goal,
        "physics": baseline,
        "profile_state": profile_state,
        "verified_options_in_saved_profile": len(legal),
        "what_if_trials": [],
        "topics_with_repeatable_telemetry": [],
        "ranked_topics_without_telemetry": list(GOAL_ORDER[goal]),
        "safe_to_apply_without_live_validation": False,
        "automatic_sto_file_supported": False,
        "warnings": [
            "A historical/recorded options list cannot validate the current live garage.",
            "Candidate order is a heuristic, NOT a predicted lap-time ranking.",
            "A trial requires driver validation; preserve the baseline.",
        ],
    }
    # Observed findings must have already passed the existing rank gate.
    from setup_assessment import rank_investigations
    eligible = rank_investigations([
        t for t in handling_topics if isinstance(t, dict)
    ], car=car)
    eligible_names = {
        _key(t.get("setting", "")) for t in eligible
    }
    out["topics_with_repeatable_telemetry"] = sorted(eligible_names)
    if not legal:
        return out

    current = dict(flatten_setup(setup))
    priority = GOAL_ORDER[goal]
    scored = []
    for option in legal:
        family = _family(option.path)
        if family not in ("front_arb", "rear_arb", "brake_bias"):
            continue
        certified = _mapping_for(profile, option.path, family)
        if certified is None:
            continue
        for topic, (controlled, physical_dir, rationale) in TUNING_TOPICS.items():
            if controlled != family or topic not in priority:
                continue
            chosen_dir = physical_dir * certified
            target = _find_adjacent(current[option.path], option, chosen_dir)
            if target is None:
                continue
            trial = _base_trial(
                option.path, current[option.path], target,
                family, topic, rationale
            )
            matched_evidence = _key(topic) in eligible_names or (
                topic == "rotation" and _key("front grip") in eligible_names
            )
            trial["has_repeatable_telemetry"] = matched_evidence
            trial["ranking_basis"] = (
                "goal_priority_plus_repeated_handling_observation"
                if matched_evidence else "goal_priority_only_no_handling_evidence"
            )
            scored.append((not matched_evidence, priority.index(topic),
                           tuple(option.path), trial))

    # A paired spring-rate exploration is mathematical, but no directional
    # link from "softer" to real lap time can be established without the car.
    # Both left/right rates must already be valid choices in the same profile.
    for axle, sections in SPRING_AXLES.items():
        spring_entries = [
            (option, section) for option in legal for section in sections
            if _family(option.path) == axle + "_spring"
            and _key(section) in [_key(x) for x in option.path[:-1]]
            and parse_spring_n_m(current[option.path]) is not None
        ]
        if len(spring_entries) != 2:
            continue
        for direction in (-1, 1):
            proposed = []
            for option, _section in spring_entries:
                target = _find_adjacent(current[option.path], option, direction)
                if target is None or parse_spring_n_m(target) is None:
                    proposed = []
                    break
                proposed.append({
                    "path": list(option.path),
                    "current": current[option.path],
                    "proposed": target,
                })
            if len(proposed) != 2:
                continue
            candidate = deepcopy(setup)
            for change in proposed:
                obj = candidate
                for key in change["path"][:-1]:
                    obj = obj[key]
                obj[change["path"][-1]] = change["proposed"]
            revised = engineering_metrics(candidate, vehicle_parameters)
            comparison = {
                "spring_rate_front_share_before_pct": baseline["spring_rate_share_front_pct"],
                "spring_rate_front_share_after_pct": revised["spring_rate_share_front_pct"],
                "ride_frequency_before_hz": baseline["ride_frequency_hz"],
                "ride_frequency_after_hz": revised["ride_frequency_hz"],
            }
            trial = {
                "family": "springs", "topic": axle + "_spring_rate_what_if",
                "changes": proposed,
                "hypothesis": ("Two-sided spring-rate sensitivity ONLY; this "
                               "does not establish ideal grip or faster lap time."),
                "review": list(REVIEW_DEPENDENCIES["springs"]),
                "status": "OFFLINE WHAT-IF ONLY — recheck ride height and tech before use",
                "estimated_lap_gain_s": None,
                "validated_handling_gain": False,
                "has_repeatable_telemetry": False,
                "ranking_basis": "spring_sensitivity_not_a_setup_recommendation",
                "sensitivity": comparison,
            }
            scored.append((True, len(priority) + 1, (axle, direction), trial))
    scored.sort(key=lambda entry: entry[:3])
    out["what_if_trials"] = [entry[3] for entry in scored]
    return out


def readable_engineering_report(report):
    """Summarize numerical calculations and the absence of performance claims."""
    physics = report["physics"]
    lines = [
        "OFFLINE V8 ENGINEERING PREVIEW — not a real car simulator",
        "Car: " + report["car"],
        "Track label: " + report["track"],
        "Goal: " + report["goal"],
        "Raw front spring-rate share: " + (
            str(physics["spring_rate_share_front_pct"]) + "%"
            if physics["spring_rate_share_front_pct"] is not None
            else "not enough corner spring data"
        ),
        "Spring/wheel calculations assume no hidden vehicle parameters.",
    ]
    if physics["ride_frequency_hz"]:
        lines.append("Estimated ride frequencies: " + ", ".join(
            axle + " " + str(hz) + " Hz"
            for axle, hz in physics["ride_frequency_hz"].items()
        ))
    if physics["theoretical_spring_sensitivity"]:
        front = physics["theoretical_spring_sensitivity"]
        lines.append(
            "THEORY ONLY: front springs -5% -> raw front share " +
            str(front["front_minus_5pct"]["front_raw_rate_share_pct"]) +
            "%; +5% -> " +
            str(front["front_plus_5pct"]["front_raw_rate_share_pct"]) +
            "%. Neither change is a verified garage setting."
        )
    if physics["spring_only_roll_front_share_pct"] is not None:
        lines.append(
            "SPRING-ONLY roll share front: " +
            str(physics["spring_only_roll_front_share_pct"]) +
            "% (excludes ARBs, tires, geometry)"
        )
    lines.extend([
        "Recorded legal choices: " + str(report["verified_options_in_saved_profile"]),
        "Off-track what-if trials: " + str(len(report["what_if_trials"])),
        "No estimated lap-time gain; no native .sto output.",
    ])
    if report.get("parameter_error"):
        lines.append(report["parameter_error"])
    if report["what_if_trials"]:
        first = report["what_if_trials"][0]
        lines.append(
            "First exploration: " + first["topic"] + " ("
            + first["ranking_basis"] + ")"
        )
    else:
        lines.append("Numerical what-if previews need actual recorded legal selections.")
    lines.append(
        "Do not directly apply an offline preview without verifying the open garage."
    )
    return "\n".join(lines)


def run_offline_export(document, goal="balanced", profile=None, vehicle_parameters=None):
    """Accept output of real garage HTML parser."""
    return what_if_trials(
        document["setup"], car=document["car"], track=document["track"],
        goal=goal, profile=profile, vehicle_parameters=vehicle_parameters,
    )


def main(argv=None):
    import argparse
    from iracing_setup_export import parse_export
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("garage_export")
    parser.add_argument("--options-profile", help="Explicit saved verified options JSON")
    parser.add_argument("--vehicle-parameters", help="Explicit sourced physical parameters JSON")
    parser.add_argument("--goal", choices=GOALS, default="balanced")
    parser.add_argument("--output", help="Write full JSON report to path")
    args = parser.parse_args(argv)
    doc = parse_export(Path(args.garage_export).read_bytes())
    profile = json.loads(Path(args.options_profile).read_text("utf-8")) if args.options_profile else None
    params = json.loads(Path(args.vehicle_parameters).read_text("utf-8")) if args.vehicle_parameters else None
    result = run_offline_export(doc, goal=args.goal, profile=profile,
                                vehicle_parameters=params)
    rendered = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", "utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
