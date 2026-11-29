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
        self.assertIn("step softer", candidates[0]["suggested"])

    def test_without_findings_shows_same_current_and_suggested(self):
        groups = suggested_rows(SAMPLE, [])
        for rows in groups.values():
            for row in rows:
                self.assertEqual(row["current"], row["suggested"])
        self.assertEqual(summarize_sheet(groups)[1], 0)


if __name__ == "__main__":
    unittest.main()
