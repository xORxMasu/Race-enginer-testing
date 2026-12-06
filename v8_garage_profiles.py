"""Conservative field classification for supported iRacing cars.

Historical iRacing documentation supports setup *families*, not a current
per-car table of legal garage values. The SDK's CarSetup snapshot is not an
editable-controls schema. Only a separately captured, validated legal-options
profile could authorize numeric suggestions.
"""
import re
from dataclasses import dataclass

SOURCES = (
    "https://www.iracing.com/2016-season-3-release-notes/",
    "https://www.iracing.com/commodores-garage-18-implementing-bump-stop/",
)

KNOWN_CARS = {
    "holden_vf_2014": "2014 Holden VF Commodore",
    "ford_fg_2014": "2014 Ford FG Falcon",
    "toyota_gr86": "Toyota GR86 Cup",
}

# Legacy V8 historical documentation is evidence of a *system*, never evidence that a
# given row is editable in a current iRacing build or session.
DOCUMENTED = {
    "spring": ("springrate", "springstiffness"),
    "spring perch": ("springperchoffset", "perchoffset"),
    "damper length": ("damperlength", "shocklength"),
    "bump stop": ("bumpstopgap", "bumprubbergap"),
    "damping": ("bumpstiffness", "reboundstiffness", "bumpdamping", "rebounddamping",
                "lscompdamping", "hscompdamping", "lsrbddamping", "hsrbddamping"),
    "drop gears": ("dropgear", "gearpair"),
}
# Additional *possible* controls. They remain unverified, even on the
# intended cars, until explicit legal garage values are captured.
POSSIBLE = {
    "anti-roll bar": ("arb", "antirollbar", "arbdiameter", "arbarmsetting", "arbpreload",
                      "arbsetting", "arbsize"),
    "bump rubber length": ("bumprubberlength",),
    "brake pads": ("brakepads",),
    "ABS dial": ("abssetting",),
    "TC dial": ("tcsetting",),
    "tire type": ("tiretype",),
    "toe": ("toe", "toein", "toeout"),
    "camber": ("camber",),
    "caster": ("caster",),
    "brake bias": ("brakebias", "brakebalance", "brakepressurebias"),
    "tire pressure": ("coldpressure", "startingpressure"),
    "differential": ("diffpreload", "differentialpreload"),
    "aero": ("wingangle", "rearwing", "wingsetting"),
}
# Displayed measurements are NOT directly actionable controls. This list
# intentionally does not ban all generic 'pressure' or 'spring' values.
OBSERVATIONS = (
    "last", "temp", "wear", "hotpressure", "rideheight", "crossweight",
    "cornerweight", "deflection", "velocity", "load", "travel", "bumprubbergap",
    "rideheight", "bumpstopengagement",
    "fenderheight", "noseweight", "treadremaining",
)

def _compact(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())

def car_id(name):
    text = _compact(name)
    # Avoid classifying any similarly named modern vehicle as a legacy car.
    if ("vf" in text and ("holden" in text or "commodore" in text)) or text == "v8supercarsholden2014":
        return "holden_vf_2014"
    if ("fg" in text and ("ford" in text or "falcon" in text)) or text == "v8supercarsford2014":
        return "ford_fg_2014"
    if text in ("toyotagr86", "toyotagr86cup", "gr86", "toyotagr86cupcar") or ("toyota" in text and "gr86" in text):
        return "toyota_gr86"
    return None


BRAKE_BIAS_FIELDS = frozenset(("brakebias", "brakebalance", "brakepressurebias"))


def fixed_control(car, path):
    """Car-specific non-adjustable control policy; never infer from numeric values."""
    if car_id(car) == "toyota_gr86" and path and _compact(path[-1]) in BRAKE_BIAS_FIELDS:
        return {"reason": "GR86 brake bias is locked at 50%; not adjustable", "value": "50%"}
    return None


def field_evidence(car, path):
    """Describe evidence only; never imply a numeric adjustment is safe."""
    if not car_id(car) or not path:
        return {"status": "unsupported", "family": None, "legal_values": None}
    if fixed_control(car, path):
        return {"status": "fixed_non_adjustable", "family": "brake bias", "legal_values": None}
    leaf = _compact(path[-1])
    if not leaf or any(term in leaf for term in OBSERVATIONS):
        return {"status": "measurement_or_unknown", "family": None, "legal_values": None}
    for family, aliases in DOCUMENTED.items():
        if leaf in aliases:
            return {"status": (
                        "historically_documented_live_unverified"
                        if car_id(car) in ("holden_vf_2014", "ford_fg_2014")
                        else "unverified"
                    ), "family": family, "legal_values": None}
    for family, aliases in POSSIBLE.items():
        if leaf in aliases:
            return {"status": "unverified", "family": family, "legal_values": None}
    return {"status": "unverified", "family": None, "legal_values": None}


@dataclass(frozen=True)
class GarageOption:
    path: tuple
    values: tuple
    origin: str

def validated_options(car, car_setup, options, *, open_setup=False):
    """Validate manually captured options without granting implied editability.

    This is an *offline verifier* for future observed garage profiles. A
    verified current session is required by callers before numeric use.
    'options' is mapping of full field path -> documented selectable values.
    Neither CarSetup alone nor this function authorizes a recommendation.
    """
    if not car_id(car) or not open_setup or not isinstance(car_setup, dict):
        return ()
    if not isinstance(options, (tuple, list)):
        return ()
    from garage_sheet import flatten_setup
    from garage_control_catalog import classify_field
    current = dict(flatten_setup(car_setup))
    result = []
    for entry in options:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        choices = entry.get("values")
        if not isinstance(path, (tuple, list)) or not isinstance(choices, (tuple, list)):
            continue
        path = tuple(str(p) for p in path)
        if not path or path not in current or len(choices) < 2:
            continue
        if fixed_control(car, path) or field_evidence(car, path)["status"] in ("measurement_or_unknown", "fixed_non_adjustable"):
            continue
        # Source snapshots include ride heights, corner/fender weights, tire
        # wear and other readouts. An untrusted numeric-options profile may
        # never turn one of those into an editable adjustment.
        if classify_field(car, path)["kind"] != "control_candidate":
            continue
        if len(set(map(str, choices))) != len(choices):
            continue
        if str(current[path]) not in tuple(map(str, choices)):
            continue
        # Captured screenshot/manual-origin records must be reviewed; we only
        # admit explicit user-verified current-session evidence.
        if entry.get("origin") != "user_verified_current_open_garage":
            continue
        result.append(GarageOption(path, tuple(map(str, choices)), entry["origin"]))
    return tuple(result)
