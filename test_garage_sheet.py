import unittest
from garage_sheet import rows_from_setup, suggested_rows, summarize_sheet\nfrom v8_garage_profiles import car_id, field_evidence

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

class GarageSheetTests(unittest.TestCase):\n    def test_supported_car_ids(self):\n        self.assertEqual(car_id("Holden VF Commodore - 2014"), "holden_vf_2014")\n        self.assertEqual(car_id("Ford FG Falcon - 2014"), "ford_fg_2014")\n        self.assertIsNone(car_id("Ferrari GT3"))\n\n    def test_unknown_car_no_diagnostic_candidate(self):\n        self.assertEqual(flagged(suggested_rows(SAMPLE, [{"setting":"Front grip"}], car="Ferrari GT3")), [])\n\n    def test_documented_perch_is_not_verified_legal_target(self):\n        data = field_evidence("Holden VF Commodore - 2014", ("Chassis","Front","SpringPerchOffset"))\n        self.assertEqual(data["status"], "historically_documented_live_unverified")\n        self.assertIsNone(data["legal_values"])\n\n    def test_readout_is_not_adjustable(self):\n        self.assertEqual(field_evidence("Ford FG Falcon - 2014", ("Chassis","Front","RideHeight"))["status"], "measurement_or_unknown")\n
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
