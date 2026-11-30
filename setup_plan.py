"""Keep a driver's setup adjustment plan visible during garage work.

The automatically generated plan is frozen on entry to the garage and is NOT
recomputed from each new current value. After the applied setup changes and
fresh complete clean laps exist, it can be replaced by new analysis.
"""
from copy import deepcopy
from garage_sheet import suggested_rows
from setup_assessment import rank_investigations


class SetupPlan:
    """Keep multiple diagnostic candidates visible, testing one change at a time.

    Recommendations are not independent setup changes to apply together.
    Tested/skipped settings are tracked per car, track and session so a
    recurring signal does not endlessly repeat the same experiment.
    """

    def __init__(self):
        self.identity = None
        self.mode = "Fine Tuning"
        self.pinned_findings = []
        self.pinned_targets = {}
        self.garage_active = False
        self.pending_new_laps = False
        self.clean_laps_since_change = 0
        self.reviewed_settings = set()
        self.review_history = []
        self.note = "Drive clean laps to receive a setup plan."

    def set_mode(self, mode):
        if mode not in ("Build Setup", "Fine Tuning"):
            raise ValueError("Unknown setup analysis mode")
        if mode == self.mode:
            return True
        if self.garage_active or self.pending_new_laps:
            return False
        self.mode = mode
        self.pinned_findings = []
        self.pinned_targets = {}
        self.note = (
            "Build Setup: evaluate larger provisional experiments with supporting evidence."
            if mode == "Build Setup" else
            "Fine Tuning: use small controlled steps around an established baseline."
        )
        return True

    @staticmethod
    def finding_key(finding):
        """Avoid proposing the same hardware adjustment on every corner."""
        return str(finding.get("setting", "")).strip().lower()

    def available(self, findings):
        car = self.identity[0] if self.identity else None
        return [
            item for item in rank_investigations(findings, car=car)
            if self.finding_key(item) not in self.reviewed_settings
        ]

    def reset_identity(self, identity):
        if identity != self.identity:
            self.identity = identity
            self.pinned_findings = []
            self.pinned_targets = {}
            self.garage_active = False
            self.pending_new_laps = False
            self.clean_laps_since_change = 0
            self.reviewed_settings = set()
            # Keep the history across track/session changes in this process.
            self.note = "Drive clean laps to receive a setup plan."

    def capture(self, findings, setup):
        """Freeze supported observations until the garage review is complete."""
        if self.garage_active or self.pending_new_laps:
            return
        choices = self.available(findings)
        if not choices:
            if self.reviewed_settings:
                self.note = (
                    "No additional untested, telemetry-supported setup suggestion. "
                    "Review prior tests or collect fresh clean laps."
                )
            return
        # The UI can show several diagnostics, but only areas with a matching
        # garage field are eligible to appear as a setup investigation.
        candidates = []
        for item in choices:
            rows = suggested_rows(
                setup, [item], mode=self.mode,
                car=(self.identity[0] if self.identity else None))
            if any(row.get("reason") for group in rows.values() for row in group):
                candidates.append(item)
        if not candidates:
            self.note = (
                "No recognized V8 garage investigation field matches the current "
                "observations. No adjustment proposed."
            )
            self.pinned_findings = []
            self.pinned_targets = {}
            return
        if self.pinned_findings and [
            self.finding_key(x) for x in self.pinned_findings
        ] == [self.finding_key(x) for x in candidates]:
            return
        self.pinned_findings = candidates[:5]
        self.pinned_targets = {}
        groups = suggested_rows(
            setup, self.pinned_findings, mode=self.mode,
            car=(self.identity[0] if self.identity else None))
        self.pinned_targets = {
            tuple(row["path"]): {
                "target": row["suggested"],
                "reason": row["reason"],
                "original": row["current"],
                "topic": row.get("diagnostic_topic"),
            }
            for group in groups.values() for row in group
            if row.get("reason") and row["suggested"] != row["current"]
        }
        self.note = (
            "REVIEW " + str(len(self.pinned_findings)) +
            " INVESTIGATION(S): " + ", ".join(
                str(x.get("setting", "Unknown")) for x in self.pinned_findings
            ) + ". Verify adjustable controls before testing."
        )

    def enter_garage(self, findings, setup):
        if not self.garage_active:
            self.capture(findings, setup)
        self.garage_active = True
        if self.pinned_findings:
            self.note = (
                "GARAGE REVIEW LOCKED — inspect the highlighted field; do not apply "
                "an unverified numerical change. Return to track if you change a legal setting."
            )

    def applied_change(self, changes=None):
        """Record an actual garage edit, without falsely assigning improvement.

        When SDK change paths are available, only a field matching a pinned
        investigation is considered tested. Unrelated edits do not consume
        the suggestion. No numeric setup advice is generated here.
        """
        changed_paths = set()
        if changes is not None:
            for item in changes:
                if isinstance(item, (tuple, list)) and item:
                    changed_paths.add(tuple(str(item[0]).split("/")))
        matched = [
            detail for path, detail in self.pinned_targets.items()
            if path in changed_paths
        ] if changes is not None else []
        # Older direct callers can omit changes; do not silently claim that
        # a specific pinned setup target was the user's actual modification.
        topic = next((x.get("topic") for x in matched if x.get("topic")), None)
        if not self.pending_new_laps:
            if topic:
                self.reviewed_settings.add(topic)
            self.review_history.append({
                "car": self.identity[0] if self.identity else None,
                "track": self.identity[1] if self.identity else None,
                "topic": topic or "unattributed garage edit",
                "state": (
                    "matching_garage_change_detected_outcome_unverified"
                    if topic else "unattributed_garage_change_detected"
                ),
                "mode": self.mode,
            })
        self.pending_new_laps = True
        self.clean_laps_since_change = 0
        self.note = (
            "Setup change detected. Compare two NEW clean completed laps before "
            "receiving the next supported investigation."
        )

    def leave_garage(self):
        if not self.garage_active:
            return False
        self.garage_active = False
        if self.pending_new_laps:
            self.note = (
                "New setup on track. Previous target stays visible while "
                "two clean comparison laps are collected (0/2)."
            )
            return True
        return False

    def refresh_after_laps(self, findings, setup, completed_laps):
        """completed_laps is the count of NEW validated laps after the edit."""
        if self.garage_active:
            return False
        if self.pending_new_laps:
            self.clean_laps_since_change = max(
                self.clean_laps_since_change, int(completed_laps)
            )
            if self.clean_laps_since_change < 2:
                self.note = (
                    "Collect clean comparison laps after setup change "
                    f"({self.clean_laps_since_change}/2)."
                )
                return False
            self.pending_new_laps = False
            self.pinned_findings = []
            self.pinned_targets = {}
            self.note = "Two new clean laps completed. Checking the next diagnostic investigation."
        choices = self.available(findings)
        if not self.pinned_findings and choices:
            self.capture(choices, setup)
        elif not choices and not self.pinned_findings:
            self.note = (
                "No additional supported setup change from current clean laps. "
                "More evidence may be needed."
            )
        return True

    def skip_current(self, findings, setup):
        """Let the driver review the next item without making garage changes."""
        if self.garage_active or self.pending_new_laps:
            return False
        if self.pinned_findings:
            current = self.pinned_findings[0]
            self.reviewed_settings.add(self.finding_key(current))
            self.review_history.append({
                "car": self.identity[0] if self.identity else None,
                "track": self.identity[1] if self.identity else None,
                "topic": self.finding_key(current),
                "state": "skipped",
                "mode": self.mode,
            })
        else:
            options = self.available(findings)
            if options:
                self.reviewed_settings.add(self.finding_key(options[0]))
            else:
                return False
        self.pinned_findings = []
        self.pinned_targets = {}
        self.capture(findings, setup)
        if not self.pinned_findings:
            self.note = (
                "No more distinct, telemetry-supported suggestions to review. "
                "Drive more clean laps or revisit your prior tests."
            )
        return True

    def findings(self, live_findings):
        if self.pinned_findings:
            return deepcopy(self.pinned_findings)
        if self.garage_active or self.pending_new_laps:
            return []
        return self.available(live_findings)[:5]

    def rows(self, setup, live_findings):
        selected = self.findings(live_findings)
        groups = suggested_rows(
            setup, selected if not (self.garage_active or self.pending_new_laps) else [], mode=self.mode,
            car=(self.identity[0] if self.identity else None)
        )
        if not (self.garage_active or self.pending_new_laps):
            return groups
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
