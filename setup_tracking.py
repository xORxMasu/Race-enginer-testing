"""Track applied iRacing garage setup values as the session YAML updates.

A comparison is made only between actual, nonempty setup field snapshots.
Changing cars or sessions starts a new baseline rather than reporting an edit.
"""
from garage_sheet import flatten_setup
from garage_control_catalog import classify_field


def setup_signature(setup, *, car=None):
    if not isinstance(setup, dict):
        return None
    # iRacing updates post-run tire readings and consumables as the garage
    # opens. Those are observations, not a changed chassis setup. Ignore them.
    volatile = (
        "lasthot", "lasttemp", "lastwear", "lastcold",
        "temperature", "tempcl", "tempcm", "tempcr",
        "tirewear", "tyrewear", "tread", "fuelused",
        "fuellap", "fuellevel", "lastlap",
    )
    rows = tuple(sorted(
        ("/".join(path), value)
        for path, value in flatten_setup(setup)
        if not any(part in "".join(path).lower() for part in volatile)
        and (car is None or classify_field(car, path)["kind"] != "readout")
    ))
    return rows or None


class SetupTracker:
    def __init__(self):
        self.identity = None
        self.signature = None
        self.changes = ()
        self.last_notice = "Waiting for iRacing garage setup values."
        self.revision = 0

    def sample(self, car, track, session, setup):
        identity = (str(car), str(track), session)
        if identity != self.identity:
            self.identity = identity
            self.signature = None
            self.changes = ()
            self.revision = 0
            self.last_notice = "Waiting for current applied iRacing garage values."
        sig = setup_signature(setup, car=car)
        if sig is None:
            if self.signature is None:
                self.last_notice = "iRacing is not exposing its current garage values."
            return False
        if self.signature is None:
            self.signature = sig
            self.last_notice = f"Current garage baseline loaded ({len(sig)} fields)."
            return False
        if sig == self.signature:
            return False
        before, after = dict(self.signature), dict(sig)
        changes = []
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                changes.append((key, before.get(key, "—"), after.get(key, "—")))
        self.signature = sig
        self.changes = tuple(changes[:15])
        self.revision += 1
        self.last_notice = (
            f"New applied garage values detected ({len(changes)} changed fields). "
            "Previous lap evidence cleared; collect new clean laps."
        )
        return True

    def report(self):
        if not self.changes:
            return self.last_notice
        return self.last_notice + "\n" + "\n".join(
            f"  {key}: {old} → {new}" for key, old, new in self.changes[:8]
        )
