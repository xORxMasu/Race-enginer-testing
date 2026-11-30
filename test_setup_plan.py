import unittest

from setup_plan import SetupPlan

BASE_SETUP = {"Chassis": {"Rear": {"ARB": "4"}}, "Drivetrain": {"BrakeBias": "55.0%"}}
CHANGED_SETUP = {"Chassis": {"Rear": {"ARB": "3"}}, "Drivetrain": {"BrakeBias": "55.0%"}}
FINDING = [{
    "setting": "Rear anti-roll bar",
    "signal": "Repeated steering corrections on throttle",
    "pct": 32.0, "votes": 3, "laps": 3,
}]


def get_row(groups, name="ARB"):
    return next(row for group in groups.values() for row in group if row["label"] == name)


class PinnedPlanTests(unittest.TestCase):
    def test_garage_entry_does_not_erase_suggestion(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.capture(FINDING, BASE_SETUP)
        self.assertIn("Inspect only", get_row(plan.rows(BASE_SETUP, FINDING))["suggested"])
        plan.enter_garage(FINDING, BASE_SETUP)
        self.assertEqual(len(plan.findings([])), 1)
        self.assertIn("Inspect only", get_row(plan.rows(BASE_SETUP, []))["suggested"])
        self.assertTrue(plan.garage_active)

    def test_changing_value_does_not_move_target(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.applied_change()
        rows = plan.rows(CHANGED_SETUP, [])
        suggestion = get_row(rows)
        self.assertEqual(suggestion["current"], "3")
        self.assertIn("Inspect only", suggestion["suggested"])
        self.assertIn("Pinned plan", suggestion["reason"])
        self.assertTrue(plan.leave_garage())
        self.assertIn("Inspect only", get_row(plan.rows(CHANGED_SETUP, []))["suggested"])

    def test_refresh_only_after_two_clean_laps(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.applied_change()
        self.assertTrue(plan.leave_garage())
        self.assertFalse(plan.refresh_after_laps([], CHANGED_SETUP, 1))
        self.assertIn("Inspect only", get_row(plan.rows(CHANGED_SETUP, []))["suggested"])
        self.assertTrue(plan.refresh_after_laps([], CHANGED_SETUP, 2))
        self.assertFalse(plan.pending_new_laps)
        self.assertEqual(plan.findings([]), [])
        self.assertEqual(get_row(plan.rows(CHANGED_SETUP, []))["reason"], "")

    def test_no_change_allows_reuse_without_reset(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        self.assertFalse(plan.leave_garage())
        self.assertFalse(plan.pending_new_laps)
        self.assertEqual(len(plan.findings(FINDING)), 1)

    def test_skipping_moves_to_another_unique_setup_area(self):
        second = {
            "setting": "Brake bias", "signal": "Corrections during braking",
            "pct": 62.0, "votes": 3, "laps": 4,
        }
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        options = FINDING + [second]
        plan.capture(options, BASE_SETUP)
        self.assertEqual(plan.findings(options)[0]["setting"], "Rear anti-roll bar")
        self.assertTrue(plan.skip_current(options, BASE_SETUP))
        self.assertEqual(plan.findings(options)[0]["setting"], "Brake bias")
        self.assertTrue(plan.skip_current(options, BASE_SETUP))
        self.assertEqual(plan.findings(options), [])
        self.assertIn("No more distinct", plan.note)

    def test_two_new_clean_laps_advance_past_tested_setting(self):
        second = {
            "setting": "Brake bias", "signal": "Corrections during braking",
            "pct": 62.0, "votes": 3, "laps": 4,
        }
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        choices = FINDING + [second]
        plan.enter_garage(choices, BASE_SETUP)
        plan.applied_change((("Chassis/Rear/ARB", "4", "3"),))
        self.assertTrue(plan.leave_garage())
        self.assertFalse(plan.refresh_after_laps(choices, CHANGED_SETUP, 1))
        self.assertEqual(plan.findings(choices)[0]["setting"], "Rear anti-roll bar")
        self.assertTrue(plan.refresh_after_laps(choices, CHANGED_SETUP, 2))
        self.assertEqual(plan.findings(choices)[0]["setting"], "Brake bias")
        self.assertEqual(plan.clean_laps_since_change, 2)
        self.assertIn("REVIEW", plan.note)

    def test_no_new_evidence_does_not_repeat_adjustment(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.applied_change((("Chassis/Rear/ARB", "4", "3"),))
        plan.leave_garage()
        self.assertTrue(plan.refresh_after_laps(FINDING, CHANGED_SETUP, 2))
        self.assertEqual(plan.findings(FINDING), [])
        self.assertIn("No additional supported", plan.note)

    def test_cannot_skip_during_evaluation(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        self.assertFalse(plan.skip_current(FINDING, BASE_SETUP))
        plan.applied_change()
        plan.leave_garage()
        self.assertFalse(plan.skip_current(FINDING, BASE_SETUP))

    def test_three_clean_laps_required_for_setup_topics(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        weak = [{**FINDING[0], "laps": 2, "votes": 2}]
        self.assertEqual(plan.available(weak), [])
        plan.capture(weak, BASE_SETUP)
        self.assertEqual(plan.pinned_findings, [])

    def test_multiple_garage_areas_are_shown_without_numeric_targets(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        braking = {
            "setting": "Braking stability", "signal": "Repeated entry corrections",
            "pct": 55.0, "votes": 3, "laps": 4,
        }
        plan.capture(FINDING + [braking], BASE_SETUP)
        self.assertEqual(len(plan.pinned_findings), 2)
        self.assertIn("2 INVESTIGATION", plan.note)
        rows = plan.rows(BASE_SETUP, FINDING + [braking])
        flagged = [row for group in rows.values() for row in group if row["reason"]]
        self.assertEqual(len(flagged), 2)
        self.assertTrue(all("Inspect only" in row["suggested"] for row in flagged))

    def test_review_history_records_skip_without_claiming_success(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.capture(FINDING, BASE_SETUP)
        self.assertTrue(plan.skip_current(FINDING, BASE_SETUP))
        self.assertEqual(plan.review_history[-1]["state"], "skipped")
        plan.reset_identity(("Ford FG Falcon - 2014", "Bathurst", 1))
        self.assertEqual(len(plan.review_history), 1)

    def test_unsupported_car_does_not_receive_setup_plan(self):
        plan = SetupPlan()
        plan.reset_identity(("Porsche 911 GT3 R", "Bathurst", 0))
        plan.capture(FINDING, BASE_SETUP)
        self.assertEqual(plan.pinned_findings, [])
        self.assertEqual(plan.rows(BASE_SETUP, FINDING)["CHASSIS"][0]["reason"], "")

    def test_unrelated_garage_change_is_not_misattributed(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.applied_change((("Drivetrain/BrakeBias", "55.0%", "54.9%"),))
        self.assertEqual(plan.review_history[-1]["topic"], "unattributed garage edit")
        self.assertNotIn("rear anti-roll bar", plan.reviewed_settings)
        self.assertEqual(plan.review_history[-1]["state"], "unattributed_garage_change_detected")

    def test_exact_pinned_field_change_is_attributed_without_pace_claim(self):
        plan = SetupPlan()
        plan.reset_identity(("Ford FG Falcon - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.applied_change((("Chassis/Rear/ARB", "4", "3"),))
        self.assertIn("rear anti-roll bar", plan.reviewed_settings)
        self.assertEqual(plan.review_history[-1]["topic"], "rear anti-roll bar")
        self.assertIn("outcome_unverified", plan.review_history[-1]["state"])

    def test_switch_car_does_not_reuse_previous_setup(self):
        plan = SetupPlan()
        plan.reset_identity(("Holden VF Commodore - 2014", "Bathurst", 0))
        plan.enter_garage(FINDING, BASE_SETUP)
        plan.reset_identity(("Ford FG Falcon - 2014", "Bathurst", 0))
        self.assertEqual(plan.findings([]), [])
        self.assertEqual(plan.pinned_targets, {})


if __name__ == "__main__":
    unittest.main()
