"""Documented Toyota GR86 handling experiments, not generic blind setup guesses.

Rules are paraphrased from the official iRacing Toyota GR86 Manual V2
(September 2024), chassis pages 11-15:
https://s100.iracing.com/wp-content/uploads/2024/09/Toyota_GR86_Manual_V2.pdf

The 2024 manual is a *historical physics reference*, not proof that any
control or option is unlocked in a newer 2026/2027 ruleset. A driver's
selected symptom is an observation, not verified telemetry diagnosis.
No public SDK garage-write capability is used here.
"""
from copy import deepcopy
import re

from garage_calibration import numeric
from garage_control_catalog import classify_field
from garage_sheet import flatten_setup
from v8_garage_profiles import car_id

MANUAL_URL = "https://s100.iracing.com/wp-content/uploads/2024/09/Toyota_GR86_Manual_V2.pdf"
RULE_VERSION = "gr86_official_manual_2024_v2"

SYMPTOMS = {
    "none": "Automatic evidence only / no reported symptom",
    "entry_understeer": "Understeer while braking / turning in",
    "entry_oversteer": "Oversteer while braking / turning in",
    "mid_understeer": "Mid-corner understeer (steady throttle)",
    "mid_oversteer": "Mid-corner oversteer (steady throttle)",
    "exit_understeer": "Understeer while accelerating",
    "exit_oversteer": "Oversteer while accelerating",
}
# Rule direction is the setting's DISPLAY VALUE direction, not universal
# stiffness direction. Each direction is sourced from the manual.
# Keep alternates to avoid ignoring the entire car when a control is missing.
RULES = (
    {"id":"front_bump_entry_understeer", "symptom":"entry_understeer",
     "family":"Damper compression", "axle":"front", "leaf":"bumpstiffness",
     "direction":-1, "page":13, "priority":1,
     "why":"The GR86 manual explains that lower front bump stiffness can reduce understeer under braking and turn-in.",
     "verify":"Similar entry speed/brake pressure: look for improved rotation without front instability."},
    {"id":"rear_rebound_entry_oversteer", "symptom":"entry_oversteer",
     "family":"Damper rebound", "axle":"rear", "leaf":"reboundstiffness",
     "direction":-1, "page":14, "priority":1,
     "why":"The GR86 manual describes lower rear rebound values as increasing resistance to extension, tending toward understeer during braking/entry.",
     "verify":"Compare rear stability on braking and steering input; check for increased entry push."},
    {"id":"front_arb_mid_understeer", "symptom":"mid_understeer",
     "family":"Anti-roll bar", "axle":"front", "leaf":"arbsetting",
     "direction":1, "page":11, "priority":1, "requires_arb_connected":True,
     "manual_choices":["1","2","3"],
     "why":"The GR86 manual says a higher FRONT ARB setting softens the connected bar and reduces cornering understeer.",
     "verify":"Compare mid-corner steering demand and yaw response; monitor roll and kerb behavior."},
    {"id":"rear_arb_mid_oversteer", "symptom":"mid_oversteer",
     "family":"Anti-roll bar", "axle":"rear", "leaf":"arbsetting",
     "direction":-1, "page":15, "priority":1, "requires_arb_connected":True,
     "manual_choices":["1","2"],
     "why":"The GR86 manual says rear ARB setting 1 is softer than setting 2; lowering the setting reduces oversteer tendency.",
     "verify":"Compare rotation and rear stability mid-corner; recheck understeer and roll."},
    {"id":"front_rebound_exit_understeer", "symptom":"exit_understeer",
     "family":"Damper rebound", "axle":"front", "leaf":"reboundstiffness",
     "direction":1, "page":13, "priority":1,
     "why":"The GR86 manual says a higher front rebound number reduces resistance to extension and can reduce understeer on acceleration.",
     "verify":"On comparable throttle traces, look for less steering demand without excessive front pitch."},
    {"id":"rear_bump_exit_understeer", "symptom":"exit_understeer",
     "family":"Damper compression", "axle":"rear", "leaf":"bumpstiffness",
     "direction":-1, "page":14, "priority":2,
     "why":"The GR86 manual says lowering rear bump stiffness can reduce understeer in the acceleration phase.",
     "verify":"Compare traction and rotation while applying throttle; do not assume faster lap time."},
    {"id":"rear_arb_exit_oversteer", "symptom":"exit_oversteer",
     "family":"Anti-roll bar", "axle":"rear", "leaf":"arbsetting",
     "direction":-1, "page":15, "priority":1, "requires_arb_connected":True,
     "manual_choices":["1","2"],
     "why":"The GR86 manual associates a softer rear ARB with less rear roll stiffness and reduced oversteer tendency while cornering; its effect specifically on exit is less certain.",
     "verify":"Compare rear traction and mid/exit stability at matched throttle; this is a lower-confidence phase transfer."},
    {"id":"front_bump_entry_oversteer", "symptom":"entry_oversteer",
     "family":"Damper compression", "axle":"front", "leaf":"bumpstiffness",
     "direction":1, "page":13, "priority":3,
     "why":"The manual says higher front bump promotes turn-in understeer; testing it against oversteer is a cautious reverse-direction hypothesis.",
     "verify":"Check for excessive front push under braking; reversing an effect is not guaranteed."},
    {"id":"front_bump_mid_understeer", "symptom":"mid_understeer",
     "family":"Damper compression", "axle":"front", "leaf":"bumpstiffness",
     "direction":-1, "page":13, "priority":3,
     "why":"Front bump influences transient entry rather than steady mid-corner balance; this is a secondary option only if entry behavior is also implicated.",
     "verify":"Monitor entry and mid-corner separately; do not treat this as a primary mid-corner cure."},
)
# Never recommend fixed GR86 50% brake bias.
PHASES = {
    "entry_understeer": "braking_turn", "entry_oversteer": "braking_turn",
    "mid_understeer": "coast_turn", "mid_oversteer": "coast_turn",
    "exit_understeer": "power_turn", "exit_oversteer": "power_turn",
}


def _key(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _axle(path):
    label = _key(" ".join(path[:-1]))
    if "front" in label:
        return "front"
    if "rear" in label:
        return "rear"
    return "general"


def _corner(path):
    label = _key(" ".join(path[:-1]))
    for name in ("leftfront", "rightfront", "leftrear", "rightrear"):
        if name in label:
            return name
    return None


def _plan_numeric_click(current, direction, *, documented_options=None):
    n = numeric(current)
    if n:
        amount, unit = n
        if unit in ("clicks", "click") and amount.is_integer():
            expected = int(amount) + direction
            return {
                "status":"provisional_native_click_counter",
                "current": str(current),
                "expected": ("+" if expected >= 0 else "") + str(expected) + " clicks",
                "action": ("+" if direction > 0 else "−") + "1 click",
                "verified_current_garage_option":False,
            }
        if documented_options is not None and unit == "" and amount.is_integer():
            choices = [str(x) for x in documented_options]
            selected = str(int(amount))
            if selected in choices:
                idx = choices.index(selected) + direction
                if 0 <= idx < len(choices):
                    return {
                        "status":"documented_option_not_live_verified",
                        "current":str(current), "expected":choices[idx],
                        "action":("+" if direction > 0 else "−") + "1 setting",
                        "verified_current_garage_option":False,
                    }
                return {"status":"documented_endstop_not_live_verified",
                        "current":str(current), "expected":None,
                        "action":"No different option documented in this direction",
                        "verified_current_garage_option":False}
    return {
        "status":"one_selection_unknown_numeric_value",
        "current":str(current), "expected":None,
        "action":("+" if direction > 0 else "−") + "1 garage selection",
        "verified_current_garage_option":False,
    }


def _fields(car, setup):
    found = []
    for path, value in flatten_setup(setup):
        if not path:
            continue
        kind = classify_field(car, path)
        if kind["kind"] == "control_candidate":
            found.append((list(path), str(value), kind))
    return found


def recommend_manual_backed(*, car, setup, symptom,
                            fixed_session=False, tech_status="unknown",
                            session_ruleset=None, evidence=None, max_results=5):
    """Rank GR86 *manual-backed* adjustment experiments for a stated problem.

    No input fault -> do not invent under/oversteer from the yaw proxy.
    The SDK often lacks reliable legal choices; test counters are provisional.
    """
    report = {
        "car":car_id(car), "symptom":symptom, "symptom_label":SYMPTOMS.get(symptom),
        "status":"no_supported_input", "candidates":[],
        "manual":MANUAL_URL, "manual_version":RULE_VERSION,
        "manual_is_current_sim_physics_verified":False,
        "actual_handling_fault_proven":False,
        "legal_next_click_verified":False,
        "tech_result_for_proposed_value_verified":False,
    }
    if car_id(car) != "toyota_gr86" or not isinstance(setup, dict):
        report["status"] = "unsupported_car_or_no_setup"
        return report
    if fixed_session:
        report["status"] = "fixed_setup_no_adjustments"
        return report
    if tech_status == "failed":
        report["status"] = "failed_tech_restore_first"
        return report
    if symptom not in PHASES:
        report["status"] = "select_handling_symptom"
        return report
    fields = _fields(car, setup)
    if not fields:
        report["status"] = "no_control_readings"
        return report
    phase = PHASES[symptom]
    qualifying = []
    for r in RULES:
        if r["symptom"] != symptom:
            continue
        candidates = [(path, value, kind) for path,value,kind in fields
                      if kind.get("family") == r["family"]
                      and _axle(path) == r["axle"] and
                      _key(path[-1]) == r["leaf"]]
        if not candidates:
            continue
        if r.get("requires_arb_connected"):
            arb = [(path,value) for path,value,_ in fields
                   if _axle(path) == r["axle"] and _key(path[-1]) == "arbsize"]
            if not arb or all(_key(value) in ("disconnected","none","off") for _, value in arb):
                continue
        # Symmetrical pair only when values currently match; changing an
        # asymmetric pair can affect crossweight/corner balance differently.
        corners = {_corner(path) for path,_,_ in candidates}
        if corners in ({"leftfront","rightfront"}, {"leftrear","rightrear"}):
            if len({value for _,value,_ in candidates}) > 1:
                continue
            selected = candidates
        elif corners == {None} or len(candidates) == 1:
            selected = candidates[:1]
        else:
            continue
        changes = []
        for path, current, _ in selected:
            step = _plan_numeric_click(current, r["direction"],
                                       documented_options=r.get("manual_choices"))
            if step["status"] == "documented_endstop_not_live_verified":
                changes = []
                break
            changes.append({"path":path, **step})
        if not changes:
            continue
        # Match phase evidence only if it has a sufficiently supported
        # count and comes from explicitly matching telemetry context.
        phase_data = evidence if isinstance(evidence, dict) else {}
        quality = phase_data.get("quality", "not_assessed")
        qualifying.append({
            "rule_id":r["id"], "family":r["family"], "axle":r["axle"],
            "symptom":symptom, "phase":phase,
            "priority":r["priority"], "changes":changes,
            "why":r["why"], "test_signal":r["verify"],
            "source":MANUAL_URL+"#page="+str(r["page"]),
            "source_manual_page":r["page"],
            "input_type":"driver_reported_handling_symptom",
            "telemetry_confirmation":"unconfirmed" if quality == "not_assessed" else quality,
            "confidence":"documented_direction_provisional",
            "not_auto_apply":True,
            "dependencies":[
                "Save a baseline before testing",
                "Check actual garage selectable option and current tech status",
                "Use one system at a time and compare matching clean laps",
                "Recheck suspension readouts, especially after springs/perch/bump rubber changes",
            ],
        })
    qualifying.sort(key=lambda r: (r["priority"], len(r["changes"]),r["rule_id"]))
    report["candidates"] = qualifying[:max_results]
    report["status"] = "manual_backed_experiments" if qualifying else "no_applicable_current_controls"
    return report


def readable_handling_result(result):
    if result.get("status") != "manual_backed_experiments":
        return "GR86 MANUAL KNOWLEDGE: "+str(result.get("status","no evidence"))
    first = result["candidates"][0]
    lines = [
        "GR86 MANUAL-BACKED HANDLING EXPERIMENT",
        "Driver-reported: "+result["symptom_label"],
        "Source: official GR86 manual p."+str(first["source_manual_page"]),
        "Control: "+first["family"]+" / "+first["axle"],
    ]
    for c in first["changes"]:
        lines.append("  "+" / ".join(c["path"])+": "+c["current"]+
                     " → "+(c["expected"] or "next actual garage selection")+
                     " ("+c["action"]+")")
    lines += [first["why"], "Test: "+first["test_signal"],
              "PROVISIONAL: verify real selectable click, tech and lap behavior; "
              "2024 manual is not a current-build legality certificate."]
    return "\n".join(lines)
