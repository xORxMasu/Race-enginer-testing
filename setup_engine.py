"""Race Engineer offline setup guidance for legacy V8 Supercars.

Conservative, driver-reported handling guidance only. Garage availability and
numeric setting ranges must be checked against the selected car in iRacing.
"""

CATEGORIES = {
    "Front": (
        "Front springs / dampers", "Front anti-roll bar", "Front ride height",
        "Steering geometry", "Front camber / toe",
    ),
    "Rear": (
        "Rear springs / dampers", "Rear anti-roll bar", "Rear ride height",
        "Rear camber / toe",
    ),
    "Tires": ("Tire pressures", "Tire temperatures / wear"),
    "Drivetrain": ("Brake bias", "Differential", "Gearing"),
}

GUIDANCE = {
    "Understeer on corner entry": (
        "Drivetrain", "Brake bias",
        "First check entry speed, trail braking, and lockups. If the car consistently "
        "pushes under braking, review brake bias availability and allowable values before any controlled test.",
    ),
    "Oversteer on corner entry": (
        "Drivetrain", "Brake bias",
        "First check brake release and downshifts. If rear instability repeats, "
        "review brake bias availability and allowable values before any controlled test.",
    ),
    "Understeer mid-corner": (
        "Front", "Front anti-roll bar",
        "At steady throttle and similar entry speed, review tires, springs, dampers and front roll balance. The telemetry cannot prove which adjustment to make.",
    ),
    "Oversteer mid-corner": (
        "Rear", "Rear anti-roll bar",
        "At steady throttle, review tires, springs, damping and rear roll balance before selecting an adjustable control.",
    ),
    "Oversteer on corner exit": (
        "Rear", "Rear anti-roll bar",
        "Check throttle application and gear choice. If rear traction remains "
        "limited, investigate rear tires, springs, damping and differential where adjustable.",
    ),
    "Poor straight-line speed": (
        "Drivetrain", "Gearing",
        "Compare exit speed, drafting and rev limiter use before considering "
        "gearing. Only test a change if the chosen car's garage allows it.",
    ),
    "Unstable under braking": (
        "Drivetrain", "Brake bias",
        "Check lockups and downshifts. If rear braking instability repeats, "
        "check legal brake bias settings only after confirming the instability source.",
    ),
}


def recommendation(symptom):
    if symptom not in GUIDANCE:
        return {"category": "Review", "setting": "Insufficient data",
                "advice": "Select a handling symptom before changing the setup."}
    category, setting, advice = GUIDANCE[symptom]
    return {"category": category, "setting": setting, "advice": advice}


def verified_car(car):
    """Identify the targeted cars without guessing which garage fields exist."""
    name = str(car or "").lower()
    if "commodore" in name and "vf" in name:
        return "Holden VF Commodore (legacy)"
    if "falcon" in name and "fg" in name:
        return "Ford FG Falcon (legacy)"
    return "Unknown or unverified car"


def snapshot(car, track, symptom, lap_report, position_report):
    """Inputs for the optional local AI. Does not transmit raw driver metadata."""
    r = recommendation(symptom)
    return {
        "car": verified_car(car),
        "track": str(track or "Unknown")[:100],
        "driver_feedback": symptom,
        "suggested_area": r["category"],
        "suggested_setting": r["setting"],
        "offline_guidance": r["advice"],
        "lap_summary": str(lap_report)[:1200],
        "sector_summary": str(position_report)[:1200],
    }
