import unittest

from dashboard_ui import classify_garage_path, group_garage_rows, garage_sections


class DashboardGroupTests(unittest.TestCase):
    def test_garage_sections_keep_source_names_and_order(self):
        groups = {
            "CHASSIS": [
                {"path": ("Chassis", "Front", "ARB"), "current": "4", "reason": ""},
                {"path": ("Chassis", "Rear", "ARB"), "current": "3", "reason": ""},
            ],
            "OTHER": [
                {"path": ("Electronics", "TractionControl"), "current": "2", "reason": ""},
            ],
        }
        sections = garage_sections(groups)
        self.assertEqual(list(sections), ["Chassis", "Electronics"])
        self.assertEqual(sections["Chassis"][1]["path"], ("Chassis", "Rear", "ARB"))
        self.assertEqual(sections["Electronics"][0]["current"], "2")

    def test_garage_sections_have_no_fabricated_placeholders(self):
        self.assertEqual(garage_sections({}), {})
        self.assertEqual(garage_sections({"OTHER": [{"path": (), "label": "Missing"}]}), {})

    def test_four_corner_mapping(self):
        self.assertEqual(classify_garage_path(("Chassis", "LeftFront", "Camber")), "LEFT FRONT")
        self.assertEqual(classify_garage_path(("Chassis", "RightFront", "RideHeight")), "RIGHT FRONT")
        self.assertEqual(classify_garage_path(("Chassis", "LeftRear", "Spring")), "LEFT REAR")
        self.assertEqual(classify_garage_path(("Chassis", "RightRear", "Spring")), "RIGHT REAR")

    def test_critical_systems(self):
        self.assertEqual(classify_garage_path(("Drivetrain", "BrakeBias")), "BRAKES")
        self.assertEqual(classify_garage_path(("Chassis", "LeftFront", "TirePressure")), "LEFT FRONT TIRE")
        self.assertEqual(classify_garage_path(("Aero", "Wing")), "AERO")

    def test_current_values_survive_mapping(self):
        groups = {"CHASSIS": [
            {"path": ("Chassis", "LeftFront", "Spring"), "label": "Spring",
             "current": "600 lb/in", "suggested": "600 lb/in", "reason": ""},
        ]}
        mapped = group_garage_rows(groups)
        self.assertEqual(mapped["LEFT FRONT"][0]["current"], "600 lb/in")


if __name__ == "__main__":
    unittest.main()
