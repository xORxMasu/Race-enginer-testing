import unittest

from garage_sheet import TABS, group_for, rows_from_setup, suggested_rows, summarize_sheet


SAMPLE = {
    "Tires": {
        "LeftFront": {"ColdPressure": "145 kPa", "LastHotPressure": "159 kPa"},
        "RightRear": {"ColdPressure": "142 kPa"},
    },
    "Chassis": {
        "Front": {"ARB": "3", "RideHeight": "56 mm"},
        "Rear": {"ARB": "4", "RideHeight": "62 mm"},
    },
    "Drivetrain": {"BrakeBias": "56.0%"},
}


class GarageSheetTests(unittest.TestCase):
    def test_empty_current_setup_is_not_invented(self):
        groups = suggested_rows(None, [{"setting": "Brake bias", "signal": "steering corrections during braking"}])
        self.assertEqual(sum(len(items) for items in groups.values()), 0)

    def test_groups_preserve_actual_values(self):
        groups = rows_from_setup(SAMPLE)
        self.assertEqual(set(groups), set(TABS))
        all_rows = [item for rows in groups.values() for item in rows]
        self.assertIn("56.0%", [row["current"] for row in all_rows])
        self.assertIn("145 kPa", [row["current"] for row in all_rows])

    def test_suggestion_is_labeled_provisional(self):
        findings = [
            {"setting": "Rear anti-roll bar", "signal": "Repeated steering corrections on throttle"},
        ]
        groups = suggested_rows(SAMPLE, findings)
        candidates = [r for rows in groups.values() for r in rows if r["reason"]]
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["current"], "4")
        self.assertTrue(candidates[0]["provisional"])
        self.assertEqual(candidates[0]["suggested"], "3")
        self.assertIn("verify", candidates[0]["reason"].lower())

    def test_applied_setup_value_restarts_suggested_number(self):
        finding = [{"setting": "Rear anti-roll bar", "signal": "Corrections on throttle"}]
        first = suggested_rows(SAMPLE, finding)
        proposed = [r for items in first.values() for r in items if r["reason"]]
        self.assertEqual(proposed[0]["suggested"], "3")
        changed = {
            "Chassis": {"Rear": {"ARB": "3"}},
        }
        second = suggested_rows(changed, finding)
        proposed_again = [r for items in second.values() for r in items if r["reason"]]
        self.assertEqual(proposed_again[0]["current"], "3")
        self.assertEqual(proposed_again[0]["suggested"], "2")

    def test_brake_bias_numeric_target_from_real_current_setting(self):
        groups = suggested_rows(
            {"Drivetrain": {"BrakeBias": "56.0%"}},
            [{"setting": "Brake bias", "signal": "Repeated steering corrections during braking"}]
        )
        proposed = [r for items in groups.values() for r in items if r["reason"]]
        self.assertEqual(len(proposed), 1)
        self.assertEqual(proposed[0]["current"], "56.0%")
        self.assertEqual(proposed[0]["suggested"], "56.1%")
        self.assertIn("confirm", proposed[0]["reason"])

    def test_front_arb_numeric_trial(self):
        groups = suggested_rows(
            {"Chassis": {"Front": {"ARB": "5"}}},
            [{"setting": "Front anti-roll bar", "signal": "Repeated steering adjustments at steady mid-corner"}]
        )
        proposed = [r for items in groups.values() for r in items if r["reason"]]
        self.assertEqual(proposed[0]["suggested"], "4")

    def test_non_count_antiroll_does_not_invent_numeric_increment(self):
        groups = suggested_rows(
            {"Chassis": {"Rear": {"ARB": "25.0 mm"}}},
            [{"setting": "Rear anti-roll bar"}]
        )
        proposed = [r for items in groups.values() for r in items if r["reason"]]
        self.assertEqual(len(proposed), 1)
        self.assertEqual(proposed[0]["suggested"], "Check softer option")

    def test_build_setup_uses_larger_provisional_trial_only_with_repeated_evidence(self):
        strong = [{
            "setting": "Rear anti-roll bar", "signal": "Repeated steering corrections on throttle",
            "votes": 3, "laps": 3,
        }]
        build = suggested_rows(SAMPLE, strong, mode="Build Setup")
        fine = suggested_rows(SAMPLE, strong, mode="Fine Tuning")
        build_row = next(r for rows in build.values() for r in rows if r["reason"])
        fine_row = next(r for rows in fine.values() for r in rows if r["reason"])
        self.assertEqual(build_row["suggested"], "2")
        self.assertEqual(fine_row["suggested"], "3")
        self.assertIn("verify legal steps", build_row["reason"])
        weak = suggested_rows(SAMPLE, [{"setting": "Rear anti-roll bar"}],
                              mode="Build Setup")
        weak_row = next(r for rows in weak.values() for r in rows if r["reason"])
        self.assertEqual(weak_row["suggested"], "3")

    def test_build_bias_candidate_requires_repeatability(self):
        finding = [{"setting": "Brake bias", "signal": "Corrections during braking",
                    "votes": 4, "laps": 4}]
        build = suggested_rows(SAMPLE, finding, mode="Build Setup")
        fine = suggested_rows(SAMPLE, finding, mode="Fine Tuning")
        build_row = next(r for rows in build.values() for r in rows if r["reason"])
        fine_row = next(r for rows in fine.values() for r in rows if r["reason"])
        self.assertEqual(build_row["suggested"], "56.3%")
        self.assertEqual(fine_row["suggested"], "56.1%")

    def test_without_findings_shows_same_current_and_suggested(self):
        groups = suggested_rows(SAMPLE, [])
        for rows in groups.values():
            for row in rows:
                self.assertEqual(row["current"], row["suggested"])
        self.assertEqual(summarize_sheet(groups)[1], 0)


if __name__ == "__main__":
    unittest.main()
