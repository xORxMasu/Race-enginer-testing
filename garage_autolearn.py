"""Passive, read-only iRacing garage intelligence.

An observed value is evidence of an *applied reading*, NOT a selectable click,
a hard garage boundary, successful tech, or a mechanically correct direction.
No SDK controls, setup files or iRacing garage values are modified here.
"""
import json
import math
import os
from pathlib import Path
import time

from garage_calibration import numeric, physically_equal, _unit_dimension
from garage_control_catalog import classify_field
from garage_sheet import flatten_setup
from v8_garage_profiles import car_id, fixed_control

SCHEMA = 1
MAX_CONTEXTS = 24
MAX_FIELDS = 260
MAX_VALUES_PER_FIELD = 24
MAX_EVENTS = 60


def _context(car, track, build, ruleset):
    identity = car_id(car)
    if identity is None:
        return None
    # Unknown build is never silently treated as a known, transferable version.
    return "|".join((identity, str(build or "unknown_build")[:80],
                     str(ruleset or "unknown_ruleset")[:80],
                     str(track or "unknown_track")[:100]))


def _path_key(path):
    return "/".join(str(part).replace("/", "_") for part in path)


def _same_value(a, b):
    return physically_equal(str(a), str(b))


def _sorted_values(values):
    def order(value):
        parsed = _unit_dimension(value)
        if parsed:
            return (0, parsed[0], parsed[1])
        number = numeric(value)
        return (1, number[1], number[0]) if number else (2, "", str(value))
    return sorted(values, key=order)


def assess_setting(car, path, current, proposed, *, observed_values=(),
                   verified_choices=None, verified_min=None, verified_max=None,
                   verified_tech_result=None):
    """Conservative legality assessment. No observed high/low becomes a hard bound.

    Verified constraints must be supplied by a separate authoritative source,
    never synthesized from the largest/smallest observed value.
    """
    path = tuple(path)
    classification = classify_field(car, path)
    if fixed_control(car, path):
        return {"status": "blocked", "reason": "GR86 brake bias is fixed at 50%."}
    if classification["kind"] != "control_candidate":
        return {"status": "blocked", "reason": "Not an independently editable confirmed control."}
    if _same_value(current, proposed):
        return {"status": "no_change", "reason": "Proposed value equals the current reading."}
    if verified_tech_result == "failed":
        return {"status": "blocked", "reason": "A verified current setup tech failure must be resolved first."}
    proposed_num = numeric(proposed)
    current_num = numeric(current)
    if not proposed_num or not current_num:
        return {"status": "unknown", "reason": "The selected setting is not a compatible numeric value."}
    if proposed_num[1] != current_num[1]:
        return {"status": "unknown", "reason": "Use the raw current garage units; display conversions do not establish legal clicks."}
    if verified_choices is not None:
        choices = [str(v) for v in verified_choices]
        if str(proposed) not in choices:
            return {"status": "blocked", "reason": "Not in the verified current garage option list."}
    if verified_min is not None and proposed_num[0] < verified_min:
        return {"status": "blocked", "reason": "Below a verified garage minimum."}
    if verified_max is not None and proposed_num[0] > verified_max:
        return {"status": "blocked", "reason": "Above a verified garage maximum."}
    if verified_choices is not None and verified_tech_result == "passed":
        return {"status": "verified", "reason": "Verified option and explicit tech pass for the matching context."}
    seen = any(_same_value(proposed, value) for value in observed_values)
    return {
        "status": "observed_needs_validation" if seen else "unknown",
        "reason": (
            "Previously observed as an applied value; not proof of an adjacent click or tech legality."
            if seen else "This value has not been observed in a matching garage context."
        ),
    }


class PassiveGarageIntelligence:
    """Learns silently when iRacing publishes applied CarSetup snapshots."""
    def __init__(self, path, clock=None):
        self.path = Path(path)
        self.clock = clock or time.time
        self.data = {"schema": SCHEMA, "contexts": {}}
        self._last = None
        self._current_key = None
        self._events = ()
        self._load()

    def _load(self):
        try:
            if self.path.is_file() and self.path.stat().st_size <= 4_000_000:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and loaded.get("schema") == SCHEMA:
                    contexts = loaded.get("contexts")
                    if isinstance(contexts, dict):
                        self.data = {"schema": SCHEMA,
                                     "contexts": dict(list(contexts.items())[-MAX_CONTEXTS:])}
        except (OSError, ValueError, TypeError):
            # Keep the old file untouched if unreadable; never delete or overwrite it.
            self.data = {"schema": SCHEMA, "contexts": {}}
            self._read_error = True

    def _persist(self):
        if getattr(self, "_read_error", False):
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False,
                                  indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def _candidate_fields(car, setup):
        found = {}
        for path, value in flatten_setup(setup):
            classification = classify_field(car, path)
            if classification["kind"] == "control_candidate":
                found[_path_key(path)] = (tuple(path), value, classification["family"])
        return found

    def observe(self, *, car, track, session, build=None, ruleset=None,
                setup=None, in_garage=False):
        """Return observed applied edits, never silent legal ranges.

        Only monitor changes while the actual garage UI is visible (when its
        signal is available). Session/build/ruleset/track changes reset the
        delta baseline. Other readouts cannot teach legal step sizes.
        """
        key = _context(car, track, build, ruleset)
        if key is None or not isinstance(setup, dict):
            self._last = None
            return {"status": "unsupported_or_missing_setup", "changes": []}
        fields = self._candidate_fields(car, setup)
        if not in_garage or not fields:
            self._last = None
            return {"status": "waiting_for_visible_garage", "changes": []}
        contexts = self.data["contexts"]
        if key not in contexts:
            if len(contexts) >= MAX_CONTEXTS:
                contexts.pop(next(iter(contexts)))
            contexts[key] = {"car_id": car_id(car), "build": build or None,
                             "ruleset": ruleset or None, "track": track or None,
                             "fields": {}, "events": [], "last_observed": 0}
        context = contexts[key]
        now = float(self.clock())
        updated = False
        for field_key, (path, value, family) in list(fields.items())[:MAX_FIELDS]:
            entry = context["fields"].setdefault(
                field_key, {"path": list(path), "family": family,
                            "observed": [], "transitions": []})
            observed = entry["observed"]
            equivalent = next((x for x in observed if _same_value(x["value"], value)), None)
            if equivalent:
                equivalent["count"] = min(100000, equivalent["count"] + 1)
                # Do not write merely because an unchanged sample arrived.
            elif len(observed) < MAX_VALUES_PER_FIELD:
                observed.append({"value": value, "count": 1})
                updated = True
        identity = (key, str(session))
        changes = []
        if self._last is not None and self._last[0] == identity:
            before = self._last[1]
            for field_key, (_, value, family) in fields.items():
                previous = before.get(field_key)
                if previous is None or _same_value(previous, value):
                    continue
                changes.append({"path": list(fields[field_key][0]),
                                "before": previous, "after": value,
                                "family": family})
            # Multiple changes in one SDK snapshot do not prove which one
            # caused the others. Single changes still don't prove one click.
            if changes:
                for change in changes[:MAX_FIELDS]:
                    field_key = _path_key(change["path"])
                    entry = context["fields"][field_key]
                    transitions = entry["transitions"]
                    if len(transitions) >= MAX_EVENTS:
                        transitions.pop(0)
                    transitions.append({"before": change["before"],
                                        "after": change["after"],
                                        "isolated": len(changes) == 1,
                                        "captured": now})
                context["events"].append({
                    "captured": now, "changes": changes[:20],
                    "coupled_or_multi_control": len(changes) > 1,
                    "adjacent_click_verified": False,
                    "tech_verified": False,
                })
                context["events"] = context["events"][-MAX_EVENTS:]
                updated = True
        self._last = (identity, {key: v[1] for key, v in fields.items()})
        self._current_key = key
        self._events = tuple(changes)
        if updated:
            context["last_observed"] = now
            self._persist()
        return {"status": "passively_observing", "changes": changes,
                "context": key, "controls": len(fields),
                "no_wizard_required": True}

    def summary(self):
        context = self.data["contexts"].get(self._current_key) or {}
        fields = context.get("fields", {})
        return {
            "context": self._current_key,
            "controls_seen": len(fields),
            "controls_with_multiple_values": sum(
                len(v.get("observed", ())) > 1 for v in fields.values()),
            "observed_transitions": sum(
                len(v.get("transitions", ())) for v in fields.values()),
            "verified_legal_limits": 0,
            "tech_status": "not_exposed_by_public_sdk",
            "last_changes": list(self._events),
            "message": (
                "Automatic garage learning: " + str(len(fields)) +
                " control candidates; " +
                str(sum(len(v.get("observed", ())) > 1 for v in fields.values())) +
                " with multiple observed values. Legal boundaries and failed-tech "
                "status remain unverified unless iRacing supplies them."
            ),
        }

    def inspect(self, car, path, current, proposed):
        key = _path_key(path)
        context = self.data["contexts"].get(self._current_key) or {}
        values = [v["value"] for v in
                  context.get("fields", {}).get(key, {}).get("observed", ())]
        result = assess_setting(car, path, current, proposed, observed_values=values)
        result["observed_values"] = _sorted_values(values)
        result["observed_min_is_legal_min"] = False
        result["observed_max_is_legal_max"] = False
        return result

    def previous_observed_value(self, car, path, current):
        context = self.data["contexts"].get(self._current_key) or {}
        field = context.get("fields", {}).get(_path_key(path), {})
        values = [x["value"] for x in field.get("observed", ())
                  if not _same_value(x["value"], current)]
        # Only show previously witnessed raw values, never interpolate.
        if not values or fixed_control(car, path):
            return None
        same_unit = [v for v in values
                     if numeric(v) and numeric(current)
                     and numeric(v)[1] == numeric(current)[1]]
        return same_unit[-1] if same_unit else None
