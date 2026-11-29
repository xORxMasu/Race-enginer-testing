"""Display-only US/Metric unit conversion helpers.

All source telemetry, logged samples and garage proposal calculations keep
their original units. Unknown/ambiguous garage values are left unchanged.
"""
import math
import re

KMH_TO_MPH = 0.6213711922
MPS_TO_MPH = 2.2369362921
L_TO_US_GAL = 0.2641720524
KPA_TO_PSI = 0.1450377377
MM_TO_IN = 1 / 25.4
KG_TO_LB = 2.2046226218
NM_TO_LBFT = 0.7375621493
NMM_TO_LBIN = 5.7101471628
NPM_TO_LBIN = 0.0057101471628


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def speed_from_mps(value, system="Metric"):
    n = number(value)
    if n is None:
        return "—"
    if system == "US":
        return f"{n * MPS_TO_MPH:.1f} mph"
    return f"{n * 3.6:.1f} km/h"


def speed_from_kmh(value, system="Metric"):
    n = number(value)
    if n is None:
        return "—"
    if system == "US":
        return f"{n * KMH_TO_MPH:.1f} mph"
    return f"{n:.1f} km/h"


def fuel_from_liters(value, system="Metric"):
    n = number(value)
    if n is None:
        return "—"
    if system == "US":
        return f"{n * L_TO_US_GAL:.1f} US gal"
    return f"{n:.1f} L"


def temperature_from_c(value, system="Metric"):
    n = number(value)
    if n is None:
        return "—"
    if system == "US":
        return f"{n * 9 / 5 + 32:.1f} °F"
    return f"{n:.1f} °C"


# Only convert explicitly unit-suffixed garage fields; percentages, click
# values, ratios and fields whose display units are unknown remain as-is.
_VALUE_WITH_UNIT = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*"
    r"(kPa|psi|mm|cm|in|kg|lbs?|N/mm|N/m|lb/in|Nm|lb-ft|°C|°F|L|liters?|US gal|gal|km/h|mph)\s*$",
    re.IGNORECASE,
)


def garage_value(value, system="Metric"):
    original = str(value)
    matched = _VALUE_WITH_UNIT.fullmatch(original)
    if not matched:
        return original
    amount = float(matched.group(1))
    unit = matched.group(2).lower()
    if system == "US":
        conversions = {
            "kpa": (KPA_TO_PSI, "psi", 1),
            "mm": (MM_TO_IN, "in", 3),
            "cm": (10 * MM_TO_IN, "in", 3),
            "kg": (KG_TO_LB, "lb", 1),
            "n/mm": (NMM_TO_LBIN, "lb/in", 1),
            "n/m": (NPM_TO_LBIN, "lb/in", 1),
            "nm": (NM_TO_LBFT, "lb-ft", 1),
            "°c": (None, "°F", 1),
            "l": (L_TO_US_GAL, "US gal", 2),
            "liter": (L_TO_US_GAL, "US gal", 2),
            "liters": (L_TO_US_GAL, "US gal", 2),
            "km/h": (KMH_TO_MPH, "mph", 1),
        }
        if unit in conversions:
            factor, target, digits = conversions[unit]
            converted = amount * factor if factor is not None else amount * 9 / 5 + 32
            return f"{converted:.{digits}f} {target}"
    else:
        conversions = {
            "psi": (1 / KPA_TO_PSI, "kPa", 1),
            "in": (25.4, "mm", 1),
            "lb": (1 / KG_TO_LB, "kg", 1),
            "lbs": (1 / KG_TO_LB, "kg", 1),
            "lb/in": (1 / NMM_TO_LBIN, "N/mm", 1),
            "lb-ft": (1 / NM_TO_LBFT, "Nm", 1),
            "°f": (None, "°C", 1),
            "gal": (1 / L_TO_US_GAL, "L", 2),
            "us gal": (1 / L_TO_US_GAL, "L", 2),
            "mph": (1 / KMH_TO_MPH, "km/h", 1),
        }
        if unit in conversions:
            factor, target, digits = conversions[unit]
            converted = amount * factor if factor is not None else (amount - 32) * 5 / 9
            return f"{converted:.{digits}f} {target}"
    return original


def unitized_lap_summary(summary, system="Metric"):
    """Display-only km/h-to-mph transformation of known summary speed lines."""
    if system != "US":
        return summary
    pattern = re.compile(
        r"(Latest avg / max speed:\s*)([\d.]+)\s*/\s*([\d.]+)\s*km/h"
    )
    def convert(match):
        a = float(match.group(2)) * KMH_TO_MPH
        b = float(match.group(3)) * KMH_TO_MPH
        return f"{match.group(1)}{a:.1f} / {b:.1f} mph"
    return pattern.sub(convert, summary)
