"""Evidence-backed capabilities for the two 2014 legacy V8 Supercars.

Documented historically does NOT imply enabled in today's garage, open
session, or legal at a particular value. CarSetup is a snapshot, not the
min/max/options schema. Do not generate numeric targets from this module.
"""
import re

SOURCES = (
    "https://www.iracing.com/2016-season-3-release-notes/",
    "https://www.iracing.com/2016-season-4-release-notes/",
    "https://www.iracing.com/commodores-garage-18-implementing-bump-stop/",
)

# Source evidence applies to both legacy cars. Name/leaf matching is
# deliberately conservative; unrecognized or read-only fields stay blocked.
DOCUMENTED = {
    "spring": ("springrate", "springstiffness", "spring"),
    "spring perch": ("springperch", "perchoffset", "shockcollar"),
    "damper length": ("damperlength", "shocklength"),
    "bump stop": ("bumpstopgap", "bumprubbergap"),
    "damping": ("bumpstiff", "reboundstiff", "bumpdamping", "rebounddamping"),
    "drop gears": ("dropgear", "gearpair"),
}
# Garage report fields that are values/results, not controls.
OBSERVATIONS = (
    "last", "temp", "wear", "hotpressure", "rideheight", "crossweight",
    "cornerweight", "deflection", "velocity", "load", "travel",
)

def car_id(name):
    text = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    if ("holden" in text or "commodore" in text) and "vf" in text:
        return "holden_vf_2014"
    if ("ford" in text or "falcon" in text) and "fg" in text and "fg01" not in text:
        return "ford_fg_2014"
    return None

def field_evidence(car, path):
    """Return documented family or unknown; never assert editability."""
    if not car_id(car) or not path:
        return {"status": "unsupported", "family": None, "legal_values": None}
    leaf = re.sub(r"[^a-z0-9]", "", str(path[-1]).lower())
    if not leaf or any(word in leaf for word in OBSERVATIONS):
        return {"status": "measurement_or_unknown", "family": None, "legal_values": None}
    for family, names in DOCUMENTED.items():
        if any(name == leaf or leaf.endswith(name) for name in names):
            return {"status": "historically_documented_live_unverified",
                    "family": family, "legal_values": None}
    return {"status": "unverified", "family": None, "legal_values": None}
