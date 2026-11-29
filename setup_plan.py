"""Keep a driver's setup adjustment plan visible during garage work.

The automatically generated plan is frozen on entry to the garage and is NOT
recomputed from each new current value. After the applied setup changes and
fresh complete clean laps exist, it can be replaced by new analysis.
"""
from copy import deepcopy
from garage_sheet import suggested_rows


class SetupPlan:
    def __init__(self):
        self.identity = None
        self.pinned_findings = []
        self.pinned_targets = {}
        self.garage_active = False
        self.pending_new_laps = False
        self.note = "Drive clean laps to receive a setup plan."

    def reset_identity(self, identity):
        if identity != self.identity:
            self.identity = identity
            self.pinned_findings = []
            self.pinned_targets = {}
            self.garage_active = False
            self.pending_new_laps = False
            self.note = "Drive clean laps to receive a setup plan."

    def capture(self, findings, setup):
        """Capture targets once, instead of chasing the live Current value."""
        if self.garage_active or self.pending_new_laps or not findings:
            return
        self.pinned_findings = deepcopy(list(findings))
        groups = suggested_rows(setup, self.pinned_findings)
        self.pinned_targets = {
            tuple(row["path"]): {
                "target": row["suggested"],
                "reason": row["reason"],
                "original": row["current"],
            }
            for group in groups.values() for row in group
            if row.get("reason") and row["suggested"] != row["current"]
        }
        self.note = (
            "Setup plan ready. Suggestions are held steady while in the garage."
        )

    def enter_garage(self, findings, setup):
        if not self.garage_active:
            self.capture(findings, setup)
        self.garage_active = True
        if self.pinned_findings:
            self.note = (
                "GARAGE PLAN LOCKED — suggestions remain visible while you "
                "adjust your car. The Current column can update independently."
            )

    def applied_change(self):
        """Marks new garage settings without discarding the plan being tested."""
        self.pending_new_laps = True
        self.note = (
            "Setup values changed. Original suggested target remains pinned. "
            "Return to track and collect two clean laps for a new analysis."
        )

    def leave_garage(self):
        """Returns whether a new applied setup requires fresh lap baselines."""
        if not self.garage_active:
            return False
        self.garage_active = False
        if self.pending_new_laps:
            self.note = (
                "New setup on track. Previous plan stays visible until "
                "two complete clean laps are analyzed."
            )
            return True
        return False

    def refresh_after_laps(self, findings, setup, completed_laps):
        if self.garage_active:
            return False
        if self.pending_new_laps:
            if completed_laps < 2:
                return False
            self.pending_new_laps = False
            self.pinned_findings = []
            self.pinned_targets = {}
            self.note = "New setup evaluated; building next recommendation."
        if findings:
            self.capture(findings, setup)
        elif not self.pending_new_laps and not self.pinned_targets:
            self.pinned_findings = []
        return True

    def findings(self, live_findings):
        if self.garage_active or self.pending_new_laps:
            return deepcopy(self.pinned_findings)
        return deepcopy(list(live_findings))

    def rows(self, setup, live_findings):
        selected = self.findings(live_findings)
        groups = suggested_rows(setup, selected if not (self.garage_active or self.pending_new_laps) else [])
        if not (self.garage_active or self.pending_new_laps):
            return groups
        # The Current column must show the newly applied value. Suggested
        # continues showing the original trial target; if it already matches
        # Current, label it as reached instead of proposing another step.
        for group in groups.values():
            for row in group:
                target = self.pinned_targets.get(tuple(row["path"]))
                if not target:
                    continue
                row["suggested"] = target["target"]
                row["reason"] = (
                    "Target reached; collect comparison laps."
                    if row["current"] == target["target"]
                    else "Pinned plan: " + target["reason"]
                )
                row["provisional"] = True
        return groups
