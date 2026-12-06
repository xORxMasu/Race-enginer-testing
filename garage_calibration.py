"""Local, user-attested LIVE iRacing garage one-step calibration.

There is no public iRacing SDK API for legal garage choices. This state
machine records only one user-confirmed real garage click, observes the SDK's
before/after current value, and requires restoring it. It cannot infer a
complete legal range or the physical direction of an ARB/damper index.
"""
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import uuid

from garage_sheet import flatten_setup
from garage_control_catalog import catalog_setup, classify_field
from v8_garage_profiles import car_id

SCHEMA = 2
# Key and exactly two options; no defaults for forces/stiffness mappings.
DIRECTION_CHOICES = {
    "Anti-roll bar": ("stiffness_direction",
                     ("numeric_increase_stiffens", "numeric_increase_softens")),
    "Damper compression": ("damping_direction",
                           ("numeric_increase_stiffens", "numeric_increase_softens")),
    "Damper rebound": ("damping_direction",
                       ("numeric_increase_stiffens", "numeric_increase_softens")),
    "Brake bias": ("bias_direction",
                   ("numeric_increase_front", "numeric_increase_rear")),
    "Toe": ("toe_direction",
            ("numeric_increase_toe_in", "numeric_increase_toe_out")),
    "Caster": ("caster_direction",
               ("numeric_increase_positive_caster", "numeric_decrease_positive_caster")),
    "Wing": ("downforce_direction",
             ("numeric_increase_downforce", "numeric_decrease_downforce")),
    "Tire starting pressure": ("pressure_direction",
                               ("numeric_increase_pressure", "numeric_decrease_pressure")),
}
# Angles/spring rate have inherent physical sign only if units are explicit.
INTRINSIC_UNIT_FAMILIES = {
    "Camber": ("deg", "°"),
    "Spring rate": ("lbs/in", "lb/in", "lbf/in", "n/mm", "n/m"),
}
SESSION_TOKENS_ARE_EPHEMERAL = True

def normalize(value):
    return "".join(c for c in str(value or "").casefold() if c.isalnum())

def numeric(value):
    m = re.fullmatch(
        r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(.*?)\s*", str(value)
    )
    if not m:
        return None
    number = float(m.group(1))
    if not math.isfinite(number):
        return None
    # Preserve symbols such as % and quote inches; normalization otherwise
    # makes an unsupported unitless number look compatible with 53.9%.
    return number, re.sub(r"\s+", "", m.group(2).casefold())

# Garage and SDK may display different physical units. Do not convert a
# control's saved legal selections for tuning: only the live iRacing garage can
# establish the selectable strings. These conversions are used EXCLUSIVELY to
# compare physical equivalence during capture/restoration and for diagnostics.
# Scale maps native value -> common SI reference for that dimension.
_UNIT_SI = {
    "kpa": ("pressure", 1.0), "psi": ("pressure", 6.894757293168361),
    "mm": ("length", 1.0), "cm": ("length", 10.0),
    "in": ("length", 25.4), '"': ("length", 25.4),
    "n/mm": ("spring_rate", 1.0), "n/m": ("spring_rate", .001),
    "lb/in": ("spring_rate", 0.175126835),
    "lbs/in": ("spring_rate", 0.175126835),
    "lbf/in": ("spring_rate", 0.175126835),
    "kg": ("mass", 1.0), "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237),
    "l": ("volume", 1.0), "usgal": ("volume", 3.785411784),
    "gal": ("volume", 3.785411784),
}


def _unit_dimension(value):
    parsed = numeric(value)
    if parsed is None:
        return None
    amount, unit = parsed
    spec = _UNIT_SI.get(unit)
    if spec is None:
        return None
    return spec[0], amount * spec[1], spec[1]


def _numeric_resolution(text):
    """Display rounding resolution in the value's original units."""
    matched = re.fullmatch(
        r"\s*[+-]?(?:\d+(?:\.(\d*))?|\.(\d+))\s*.*?", str(text)
    )
    if not matched:
        return 1.0
    digits = matched.group(1)
    if digits is None:
        digits = matched.group(2) or ""
    return 10 ** -len(digits)


def physically_equal(a, b):
    """Compare explicitly convertible garage values without hiding real steps.

    Identical units require exact numeric equality, since even a small change
    can be one legal iRacing click. Different units may differ by display
    rounding; use only the combined half-last-digit tolerance.
    """
    first, second = numeric(a), numeric(b)
    if first is None or second is None:
        return str(a).strip() == str(b).strip()
    if first[1] == second[1]:
        return first[0] == second[0]
    p, q = _unit_dimension(a), _unit_dimension(b)
    if p is None or q is None or p[0] != q[0]:
        return False
    tolerance = (
        _numeric_resolution(a) * p[2] / 2 +
        _numeric_resolution(b) * q[2] / 2 + 1e-8
    )
    return abs(p[1] - q[1]) <= tolerance


def compatible_units(a, b):
    """Only known physically convertible units can differ at capture."""
    first, second = numeric(a), numeric(b)
    if first is None or second is None:
        return False
    if first[1] == second[1]:
        return True
    p, q = _unit_dimension(a), _unit_dimension(b)
    return bool(p and q and p[0] == q[0])


def _display_delta(a, b):
    p, q = _unit_dimension(a), _unit_dimension(b)
    if p and q and p[0] == q[0]:
        if p[0] == "pressure":
            return f"{q[1] - p[1]:+.2f} kPa / {(q[1]-p[1])/6.894757293168361:+.3f} psi"
        return f"{q[1]-p[1]:+.3f} {p[0]} (SI reference)"
    first, second = numeric(a), numeric(b)
    if first and second and first[1] == second[1]:
        return f"{second[0]-first[0]:+.5g} {first[1]}"
    return "not comparable"


def _identity(snapshot):
    if not isinstance(snapshot, dict) or not snapshot.get("connected"):
        raise ValueError("Connect to a LIVE iRacing session first.")
    if snapshot.get("in_garage") is not True:
        raise ValueError("Enter the iRacing garage; the car must not be on track.")
    if not isinstance(snapshot.get("setup"), dict):
        raise ValueError("The SDK is not exposing CarSetup.")
    identity = car_id(snapshot.get("car"))
    if not identity:
        raise ValueError("Unsupported car: expected Toyota GR86, 2014 Holden VF or Ford FG.")
    if not normalize(snapshot.get("track")):
        raise ValueError("Track identity unavailable from iRacing.")
    session = snapshot.get("session_num")
    if isinstance(session, bool) or not isinstance(session, int) or session < 0:
        raise ValueError("SessionNum not available.")
    return identity, normalize(snapshot["track"]), session

def _validate_live(snapshot, expected):
    actual = _identity(snapshot)
    if actual != expected:
        raise ValueError("Car, track, or live session changed. Start again.")
    return snapshot["setup"]

def _fields(setup):
    return dict(flatten_setup(setup))

def _read(setup, path):
    values = _fields(setup)
    if path not in values:
        raise ValueError("Selected field disappeared from the current garage.")
    return values[path]

def control_choices(setup, *, car, track=""):
    """Return candidate field paths; they are NOT automatically editable."""
    catalog = catalog_setup(setup, car=car, track=track)
    return [{
        "path": tuple(field["path"]),
        "value": field["value"],
        "family": field["family"],
        "label": " › ".join(field["path"]) + "   [" + field["value"] + "]",
    } for field in catalog["fields"] if field["kind"] == "control_candidate"]

def _readout_only_changes(before, after, selected, car):
    diffs = []
    for path in sorted(set(before) | set(after)):
        if physically_equal(before.get(path), after.get(path)):
            continue
        if path == selected:
            continue
        classification = classify_field(car, path)
        if classification["kind"] != "readout":
            diffs.append(" › ".join(path))
    return diffs

class LiveGarageCalibration:
    """Explicit capture-start → single-click → restore → attest workflow.

    A runtime UUID prevents carrying approval into a later app launch even if
    iRacing reuses SessionNum. Two observed options prove only those two
    values were selected; the user must attest they made EXACTLY one click.
    """
    def __init__(self, runtime_id=None):
        self.runtime_id = runtime_id or uuid.uuid4().hex
        self.pending = None

    def start(self, snapshot, path):
        identity = _identity(snapshot)
        path = tuple(path)
        choices = control_choices(snapshot["setup"], car=snapshot["car"],
                                  track=snapshot["track"])
        picked = next((x for x in choices if x["path"] == path), None)
        if picked is None:
            raise ValueError("Not a recognized garage control candidate.")
        current = _read(snapshot["setup"], path)
        if numeric(current) is None:
            raise ValueError("This field has no parseable numeric current value.")
        self.pending = {
            "identity": identity, "path": path, "family": picked["family"],
            "before": _fields(snapshot["setup"]), "original": current,
            "car": snapshot["car"], "track": snapshot["track"],
            "stage": "started",
        }
        return {
            "path": list(path), "family": picked["family"],
            "current": current, "instruction": "Make EXACTLY one click in iRacing.",
        }

    def observe_one_click(self, snapshot, *, user_attests_one_click=False):
        p = self._pending("started")
        if user_attests_one_click is not True:
            raise ValueError("Confirm you made exactly one real iRacing garage click.")
        setup = _validate_live(snapshot, p["identity"])
        after = _fields(setup)
        target = _read(setup, p["path"])
        old_num, new_num = numeric(p["original"]), numeric(target)
        if not new_num:
            raise ValueError(
                "The SDK returned a non-numeric changed value for " +
                " › ".join(p["path"]) + ": starting " + repr(p["original"]) +
                ", currently " + repr(target) + "."
            )
        if not compatible_units(p["original"], target):
            raise ValueError(
                "Incompatible garage units for " + " › ".join(p["path"]) +
                ": start " + repr(p["original"]) +
                ", SDK now " + repr(target) +
                ". PSI↔kPa and other explicitly known unit pairs are supported; "
                "this pair cannot be compared safely."
            )
        if physically_equal(p["original"], target):
            raise ValueError(
                "iRacing SDK still shows no physical change for " +
                " › ".join(p["path"]) + ". Start: " + repr(p["original"]) +
                "; now: " + repr(target) + ". Check you clicked the SAME field, "
                "press Apply in the iRacing garage, then retry B after the SDK "
                "updates. Switching PSI/kPa without changing pressure is not "
                "a valid setup click."
            )
        others = _readout_only_changes(p["before"], after, p["path"], p["car"])
        if others:
            raise ValueError("Other garage controls/unknown fields also changed: " +
                             ", ".join(others[:4]) +
                             ". If iRacing changed a coupled setting, restore it; "
                             "do not attest this as an independent one-click option.")
        p["observed"] = target
        p["stage"] = "changed"
        return {
            "current": p["original"], "observed_one_click": target,
            "note": "Now restore the previous value in iRacing before saving.",
        }

    def confirm_restored(self, snapshot):
        p = self._pending("changed")
        setup = _validate_live(snapshot, p["identity"])
        restored = _read(setup, p["path"])
        if not physically_equal(restored, p["original"]):
            raise ValueError(
                "The original garage value is not restored for " +
                " › ".join(p["path"]) + ". Start: " + repr(p["original"]) +
                "; SDK now: " + repr(restored) +
                ". Restore the original pressure/value, press Apply in iRacing, "
                "and try C again."
            )
        others = _readout_only_changes(p["before"], _fields(setup),
                                       p["path"], p["car"])
        if others:
            raise ValueError("Other controls have not returned to baseline.")
        p["stage"] = "restored"
        return {"restored": restored, "ready_to_attest": True}

    def complete(self, *, physical_direction=None, user_attests_restored=False):
        p = self._pending("restored")
        if user_attests_restored is not True:
            raise ValueError("Confirm you restored the actual garage control.")
        key_and_allowed = DIRECTION_CHOICES.get(p["family"])
        mapping = None
        if key_and_allowed:
            key, allowed = key_and_allowed
            if physical_direction:
                if physical_direction not in allowed:
                    raise ValueError("Unknown force/physical mapping.")
                mapping = {key: physical_direction}
            else:
                mapping = {}
        else:
            if physical_direction:
                raise ValueError("This control has no defined physical mapping selector.")
            mapping = {}
        # Only two confirmed selections, in their numeric order. Nothing
        # beyond them is inferred to be a valid iRacing garage choice.
        original, observed = p["original"], p["observed"]
        original_si, observed_si = _unit_dimension(original), _unit_dimension(observed)
        if original_si and observed_si and original_si[0] == observed_si[0]:
            ordering = lambda x: _unit_dimension(x)[1]
        else:
            ordering = lambda x: numeric(x)[0]
        options = sorted([original, observed], key=ordering)
        entry = {
            "path": list(p["path"]), "values": options,
            "origin": "user_verified_current_open_garage",
            "family": p["family"],
            "capture_method": "real_SDK_before_one_user_attested_click_and_restore",
            "current_at_capture": original,
            "original_restored": True,
            "complete_legal_range_known": False,
            "mixed_units_at_capture": numeric(original)[1] != numeric(observed)[1],
            "source_raw_values_preserved": True,
            "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            **mapping,
        }
        result = {
            "identity": p["identity"], "car": p["car"],
            "track": p["track"], "runtime_id": self.runtime_id,
            "entry": entry,
        }
        self.pending = None
        return result

    def cancel(self):
        self.pending = None

    def _pending(self, stage):
        if not self.pending or self.pending.get("stage") != stage:
            raise ValueError("Wrong capture step. Start a new calibration.")
        return self.pending

def merge_capture(existing, captured):
    """Do not reuse settings from a different process/session/track/car."""
    if not isinstance(captured, dict):
        raise TypeError("Expected completed capture")
    identity = tuple(captured["identity"])
    old = existing if isinstance(existing, dict) else {}
    valid_old = (old.get("runtime_id") == captured["runtime_id"]
                 and old.get("car_id") == identity[0]
                 and normalize(old.get("track")) == identity[1]
                 and old.get("session_num") == identity[2]
                 and old.get("verified_current_session") is True
                 and old.get("session_open") is True)
    options = [
        deepcopy(x) for x in old.get("options", [])
        if isinstance(x, dict) and
        tuple(x.get("path") or ()) != tuple(captured["entry"]["path"])
    ] if valid_old else []
    options.append(deepcopy(captured["entry"]))
    return {
        "schema": SCHEMA, "car_id": identity[0],
        "track": captured["track"],
        "session_num": identity[2],
        "verified_current_session": True, "session_open": True,
        "runtime_id": captured["runtime_id"],
        "options": options,
        "warning": ("USER-ATTESTED observation of ONE adjacent garage click "
                    "and restoration, not independently verified editability "
                    "or a complete legal range; re-check every session."),
    }

def load_runtime_profile(path, *, runtime_id, snapshot):
    """Reject stale files, even if a reused SessionNum happens to match."""
    if not Path(path).is_file():
        return {}
    try:
        profile = json.loads(Path(path).read_text(encoding="utf-8"))
        identity = _identity(snapshot)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}
    if not isinstance(profile, dict):
        return {}
    if (profile.get("runtime_id") != runtime_id or
        profile.get("car_id") != identity[0] or
        normalize(profile.get("track")) != identity[1] or
        profile.get("session_num") != identity[2]):
        return {}
    return profile

def save_profile(path, profile):
    """Atomic local-only write, no network, no raw telemetry."""
    path = Path(path)
    if not isinstance(profile, dict) or not profile.get("options"):
        raise ValueError("Nothing was calibrated.")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Do not rely on guessable file names; atomic replace avoids half-files.
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
    return path
