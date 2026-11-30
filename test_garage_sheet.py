import unittest
from garage_sheet import rows_from_setup, suggested_rows, summarize_sheet

SAMPLE = {
    "Tires": {"LeftFront": {"ColdPressure": "145 kPa", "LastHotPressure": "159 kPa"}},
    "Chassis": {
        "Front": {"SpringRate": "160 N/mm", "ARB": "3", "RideHeight": "56 mm"},
        "Rear": {"SpringRate": "180 N/mm", "ARB": "4", "RideHeight": "62 mm"},
    },
    "Drivetrain": {"BrakeBias": "56.0%"},
}

def flagged(groups):
    return [r for rows in groups.values() for r in rows if r["reason"]]

class GarageSheetTests(unittest.TestCase):
    def test_never_invents_missing_setup(self):
        self.assertEqual(summarize_sheet(suggested_rows(None, [{"setting":"Front grip"}]))[0], 0)

    def test_source_values_are_preserved(self):
        values = [r["current"] for rows in rows_from_setup(SAMPLE).values() for r in rows]
        self.assertIn("160 N/mm", values)
        self.assertIn("159 kPa", values)

    def test_front_diagnosis_uses_front_not_rear(self):
        result = flagged(suggested_rows(SAMPLE, [{"setting":"Front grip", "signal":"steady corner adjustments"}]))
        self.assertEqual(len(result), 1)
        self.assertIn("Front", result[0]["path"])
        self.assertIn("SpringRate", result[0]["path"])

    def test_rear_diagnosis_is_not_arb_only(self):
        result = flagged(suggested_rows(SAMPLE, [{"setting":"Rear traction", "signal":"exit corrections"}]))
        self.assertEqual(len(result), 1)
        self.assertIn("Rear", result[0]["path"])
        self.assertIn("SpringRate", result[0]["path"])

    def test_unverified_arb_never_makes_up_clicks(self):
        result = flagged(suggested_rows({"Chassis":{"Rear":{"ARB":"4"}}},
                    [{"setting":"Rear anti-roll bar"}], mode="Build Setup"))
        self.assertEqual(len(result), 1)
        self.assertNotEqual(result[0]["suggested"], "3")
        self.assertIn("no verified target", result[0]["suggested"])

    def test_unverified_brake_bias_never_makes_up_steps(self):
        result = flagged(suggested_rows(SAMPLE, [{"setting":"Brake bias","signal":"braking"}]))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["current"], "56.0%")
        self.assertNotIn("56.1%", result[0]["suggested"])

    def test_measured_values_are_never_selected_as_adjustments(self):
        result = flagged(suggested_rows({"Tires":{"LeftFront":{"LastHotPressure":"159 kPa"}}},
                    [{"setting":"Front grip"}]))
        self.assertEqual(result, [])

    def test_no_findings_does_not_make_any_advice(self):
        groups = suggested_rows(SAMPLE, [])
        self.assertEqual(summarize_sheet(groups)[1], 0)
        self.assertTrue(all(r["current"] == r["suggested"]
                            for rows in groups.values() for r in rows))

    def test_unknown_signal_is_not_turned_into_setup_target(self):
        self.assertEqual(flagged(suggested_rows(SAMPLE, [{"setting":"Wing angle"}])), [])

if __name__ == "__main__":
    unittest.main()
