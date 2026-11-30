import unittest

from setup_engine import CATEGORIES, GUIDANCE, recommendation, snapshot, verified_car


class SetupEngineerTests(unittest.TestCase):
    def test_handling_guidance_has_valid_section_and_setting(self):
        for symptom in GUIDANCE:
            r = recommendation(symptom)
            self.assertIn(r["category"], CATEGORIES)
            self.assertIn(r["setting"], CATEGORIES[r["category"]])
            self.assertTrue(r["advice"])

    def test_no_made_up_numeric_setting(self):
        r = recommendation("Oversteer on corner exit")
        self.assertIn("investigate", r["advice"].lower())
        self.assertEqual(r["category"], "Rear")

    def test_legacy_car_detection(self):
        self.assertIn("Commodore", verified_car("V8 Supercar Holden VF Commodore - 2014"))
        self.assertIn("Falcon", verified_car("V8 Supercar Ford FG Falcon - 2014"))
        self.assertIn("unverified", verified_car("GT3 Ferrari"))

    def test_snapshot_excludes_personal_details(self):
        s = snapshot("Holden VF Commodore", "Bathurst", "Understeer mid-corner",
                     "2 laps", "Sector 2")
        self.assertNotIn("player_id", s)
        self.assertIn("driver_feedback", s)


if __name__ == "__main__":
    unittest.main()
