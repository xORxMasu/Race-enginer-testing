"""Read the official iRacing DriverInfo.DriverSetupPassedTech signal safely.

This reports the *current setup* tech result when supplied by the live
session YAML. It does not give the failing component, garage click limits,
or proof that changing any particular ride height will fix the issue.
"""
from hashlib import sha256
import json

from garage_control_catalog import classify_field
from garage_sheet import flatten_setup
from garage_calibration import numeric, physically_equal
from v8_garage_profiles import car_id


def setup_fingerprint(car, track_path, setup, *, version=None, ruleset=None):
    """All non-readout known/unknown fields are included in hash.

    Unknown control labels MUST be preserved here or a change to an unlisted
    control could falsely inherit the prior tech pass.
    """
    if car_id(car) is None or not isinstance(setup, dict):
        return None
    fields = []
    for path, value in flatten_setup(setup):
        kind = classify_field(car, path)["kind"]
        if kind == "readout":
            continue
        fields.append([list(path), str(value)])
    if not fields:
        return None
    body = json.dumps({
        "car": car_id(car), "track": str(track_path or ""),
        "version": str(version or "unknown"),
        "ruleset": str(ruleset or "unknown"),
        "controls": sorted(fields, key=lambda x: x[0]),
    }, sort_keys=True, separators=(",", ":"))
    return sha256(body.encode("utf-8")).hexdigest()


def extract_tech_result(driver_info):
    """Only a present, unambiguous driver setup result can be authoritative.

    Many sessions omit the field. Never coerce strings (e.g. 'false') or a
    default missing value into a failed/valid tech status.
    """
    if not isinstance(driver_info, dict):
        return {"status": "unknown", "source": "missing_driver_info"}
    value = driver_info.get("DriverSetupPassedTech")
    if not (isinstance(value, bool) or
            isinstance(value, int) and value in (0, 1)):
        return {"status": "unknown", "source": "sdk_tech_status_missing"}
    load_type = str(driver_info.get("DriverSetupLoadTypeName") or "").strip().lower()
    if load_type == "invalid":
        return {"status": "unknown", "source": "invalid_setup_load_type"}
    # The SDK can report pass=0 before a setup has been loaded. Require
    # a concrete name or an explicit valid load classification.
    if (not driver_info.get("DriverSetupName")
            and load_type not in ("user", "iracing", "baseline", "current",
                                  "default", "fixed", "shared")):
        return {"status": "unknown", "source": "setup_identity_not_available"}
    return {
        "status": "passed" if value else "failed",
        "source": "iracing_driverinfo_driver_setup_passed_tech",
        "name": str(driver_info.get("DriverSetupName") or "")[:100],
        "load_type": load_type,
    }


def _control_readouts(car, setup):
    if not isinstance(setup, dict):
        return {}
    return {
        tuple(path): value for path, value in flatten_setup(setup)
        if classify_field(car, path)["kind"] != "readout"
    }


def _one_safe_rollback_group(differences):
    """Only a single control or matching symmetric pair can be suggested.

    A previous passing snapshot is NOT a proof which edit caused failure.
    """
    if any(item["current"] is None or item["previous_passing"] is None
           for item in differences):
        return False
    if len(differences) == 1:
        return True
    if len(differences) != 2:
        return False
    first, second = differences
    a, b = first["path"], second["path"]
    if len(a) != len(b) or a[-1] != b[-1]:
        return False
    paired = ({a[-2], b[-2]} in
              ({"LeftFront", "RightFront"}, {"LeftRear", "RightRear"}))
    return (paired and first["current"] == second["current"] and
            first["previous_passing"] == second["previous_passing"])


def _ride_readouts(setup):
    if not isinstance(setup, dict):
        return {}
    return {
        tuple(path): value for path, value in flatten_setup(setup)
        if path and path[-1].lower() in ("rideheight", "staticrideheight")
    }


class GarageTechMonitor:
    """In-memory exact-setup tech evidence and cautious ride-height contrasts."""
    def __init__(self):
        self.session_identity = None
        self.last_pass = None
        self.last_status = {
            "status": "unknown", "source": "not_connected", "setup_hash": None,
            "ride_height_contrasts": [],
        }

    def observe(self, *, driver_info, car, track, session, setup,
                version=None, ruleset=None, connected=True):
        identity = (car_id(car), str(track), str(session),
                    str(version), str(ruleset))
        if identity != self.session_identity:
            self.session_identity = identity
            self.last_pass = None
        result = extract_tech_result(driver_info) if connected else {
            "status": "unknown", "source": "not_connected"}
        digest = setup_fingerprint(car, track, setup, version=version,
                                   ruleset=ruleset)
        if digest is None:
            result = {"status": "unknown", "source": "no_current_car_setup"}
        result = dict(result)
        result["setup_hash"] = digest
        result["ride_height_contrasts"] = []
        result["specific_illegal_setting_known"] = False
        result["previous_pass_control_differences"] = []
        result["rollback_group"] = []
        if result["status"] == "failed" and self.last_pass is not None:
            controls = _control_readouts(car, setup)
            previous = self.last_pass.get("controls", {})
            for path in sorted(set(controls) | set(previous)):
                old, current = previous.get(path), controls.get(path)
                if old is not None and current is not None and physically_equal(old, current):
                    continue
                result["previous_pass_control_differences"].append({
                    "path": list(path),
                    "current": str(current) if current is not None else None,
                    "previous_passing": str(old) if old is not None else None,
                    "source": "observed_previous_reported_pass_same_session",
                    "cause_proven": False, "current_selection_verified": False,
                })
            differences = result["previous_pass_control_differences"]
            if _one_safe_rollback_group(differences) and all(
                    classify_field(car, d["path"])["kind"] == "control_candidate"
                    for d in differences):
                result["rollback_group"] = differences
            for path, value in _ride_readouts(setup).items():
                baseline = self.last_pass["heights"].get(path)
                if baseline is None or physically_equal(value, baseline):
                    continue
                a, b = numeric(baseline), numeric(value)
                if not a or not b or a[1] != b[1]:
                    continue
                result["ride_height_contrasts"].append({
                    "path": list(path), "tech_pass_readout": baseline,
                    "failed_tech_readout": value,
                    "delta": round(b[0] - a[0], 4), "unit": a[1],
                    "is_proven_failure_cause": False,
                })
        if result["status"] == "passed" and digest:
            self.last_pass = {
                "digest": digest, "heights": _ride_readouts(setup),
                "controls": _control_readouts(car, setup),
            }
        self.last_status = result
        return result


def readable_tech(result):
    status = result.get("status") if isinstance(result, dict) else "unknown"
    if status == "failed":
        lines = ["IRACING REPORTS: FAILED TECH — do not apply or drive this trial.",
                 "Review coupled ride heights, spring perch, bump rubbers, "
                 "suspension and current garage technical inspection."]
        if result.get("rollback_group"):
            lines.append("ACTIONS: try restoring the exact previous reported "
                         "tech-pass control value(s), then Apply and recheck tech:")
            for item in result["rollback_group"]:
                lines.append("  " + " / ".join(item["path"]) + ": " +
                             item["current"] + " → " +
                             item["previous_passing"] + " (reversion test, "
                             "not a confirmed diagnosis or guaranteed tech fix)")
        elif result.get("previous_pass_control_differences"):
            lines.append("Several controls differ from the prior reported pass. "
                         "The failing one is unknown; restore the known passing "
                         "setup as a complete saved configuration, then inspect.")
        for change in result.get("ride_height_contrasts", ())[:8]:
            lines.append("  " + " / ".join(change["path"]) + ": " +
                         change["tech_pass_readout"] + " -> " +
                         change["failed_tech_readout"] +
                         " (previous tech pass vs failed setup; causation unproven)")
        return "\n".join(lines)
    if status == "passed":
        return ("IRACING REPORTS: PASSED TECH for current SDK setup snapshot. "
                "This does not certify unobserved neighboring values.")
    return "TECH STATUS: UNKNOWN — iRacing has not exposed a reliable current setup result."
