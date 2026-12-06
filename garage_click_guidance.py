"""Explain a small iRacing setup test as clicks without manufacturing legal steps.

A native '+7 clicks' display is a counter, not a verified selectable list.
A spring rate of '250 lbs/in' has no inherent '+1 click = X lbs/in'.
Only explicit, ordered, current-session garage options justify an exact
one-/two-click target. The app never clicks the garage automatically.
"""
from garage_calibration import numeric, physically_equal, _unit_dimension
from garage_control_catalog import classify_field
from v8_garage_profiles import fixed_control

CLICK_FAMILIES = frozenset(("Damper compression", "Damper rebound"))


def _compared_direction(current, reference):
    old, new = numeric(current), numeric(reference)
    if old is None or new is None:
        return None
    a, b = _unit_dimension(current), _unit_dimension(reference)
    if a and b and a[0] == b[0]:
        delta = b[1] - a[1]
    elif old[1] == new[1]:
        delta = new[0] - old[0]
    else:
        return None
    return 1 if delta > 1e-10 else -1 if delta < -1e-10 else 0


def click_plan(*, car, path, current, reference, clicks=1,
               verified_options=None, verified_origin=None,
               tech_status="unknown", fixed_session=False):
    """Return a controlled test instruction, never an assumed legal range.

    Verified choices MUST be ordered current-session options with an explicit
    trusted origin. Historic/imported choices are not accepted.
    """
    path = tuple(path)
    status = {
        "path": list(path), "current": str(current),
        "observed_alternative": str(reference),
        "target": None, "clicks": None, "direction": None,
        "status": "unknown", "legal_option_verified": False,
        "tech_pass_verified_for_target": False,
        "test_not_causal_claim": True,
    }
    if fixed_control(car, path) or classify_field(car, path)["kind"] != "control_candidate":
        return dict(status, status="blocked", instruction="Readout, unknown or fixed setting — do not adjust.")
    if fixed_session:
        return dict(status, status="blocked", instruction="Fixed-setup session — no garage adjustments.")
    if tech_status == "failed":
        return dict(status, status="blocked", instruction="Failed tech — restore a known passing setup first.")
    if clicks not in (1, 2):
        return dict(status, status="blocked", instruction="Only small 1- or 2-click trials are supported.")
    if physically_equal(current, reference):
        return dict(status, status="no_change", instruction="The current value already matches the reference.")
    direction = _compared_direction(current, reference)
    if direction is None:
        return dict(status, status="unknown_direction",
                    instruction="Observed alternative: " + str(reference) +
                    ". Garage up/down direction is not established for these displayed values.")
    if direction == 0:
        return dict(status, status="no_change", instruction="Physically equivalent values in different display units.")
    label = "UP" if direction > 0 else "DOWN"
    status.update({"direction": label, "clicks": clicks})
    if verified_options is not None and verified_origin == "current_session_live_garage_options":
        options = [str(v) for v in verified_options]
        if len(options) < 2 or len(set(options)) != len(options):
            return dict(status, status="invalid_verified_options",
                        instruction="Current garage options are incomplete or duplicated.")
        # Garage option order defines the physical arrow/click.
        cur_idx = next((i for i, v in enumerate(options)
                        if physically_equal(v, current)), None)
        target_idx = next((i for i, v in enumerate(options)
                           if physically_equal(v, reference)), None)
        if cur_idx is None or target_idx is None:
            return dict(status, status="invalid_verified_options",
                        instruction="Current/reference values do not occur in the verified option list.")
        increment = 1 if target_idx > cur_idx else -1
        actual = min(clicks, abs(target_idx-cur_idx))
        if cur_idx + increment*actual < 0 or cur_idx + increment*actual >= len(options):
            return dict(status, status="at_verified_endstop",
                        instruction="No further selectable option in this direction.")
        nextval = options[cur_idx+increment*actual]
        return dict(status, target=nextval,
                    clicks=actual, direction="UP" if increment > 0 else "DOWN",
                    status="verified_current_session_option",
                    legal_option_verified=True,
                    instruction="Click " + ("UP" if increment > 0 else "DOWN") +
                    " " + str(actual) + (" time" if actual == 1 else " times") +
                    ": " + str(current) + " → " + nextval +
                    ". Apply in iRacing and recheck technical inspection.")
    # Native damper labels express signed numbers of clicks. A provisional
    # expected counter is possible; garage boundary/step remain unverified.
    old, new = numeric(current), numeric(reference)
    if (old and new and old[1] in ("clicks", "click") and
            new[1] in ("clicks", "click") and
            old[0].is_integer() and new[0].is_integer() and
            classify_field(car, path)["family"] in CLICK_FAMILIES):
        actual = min(clicks, int(abs(new[0] - old[0])))
        expected = int(old[0]) + direction*actual
        expected_text = ("+" if expected >= 0 else "") + str(expected) + " clicks"
        return dict(status, target=expected_text, clicks=actual,
                    status="predicted_native_click_counter_unverified",
                    instruction="Test " + ("+" if direction > 0 else "−") +
                    str(actual) + (" click" if actual == 1 else " clicks") +
                    " (" + label + "): " + str(current) + " → expected " +
                    expected_text + ". Confirm the actual displayed value after Apply; "
                    "this has NOT been verified as a selectable click or tech pass.")
    return dict(status, status="one_selection_unknown_value",
                instruction="Test " + ("+" if direction > 0 else "−") +
                str(clicks) + " garage selection" + ("s" if clicks != 1 else "") +
                " (" + label + ") from " + str(current) +
                " toward the observed " + str(reference) +
                ". The next legal numeric value is not known yet; "
                "Race Engineer will read the applied result when iRacing publishes it.")


def click_plan_report(change):
    return str(change.get("instruction") or "No supported garage trial.")
