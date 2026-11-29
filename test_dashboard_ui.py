import unittest

from dashboard_ui import classify_garage_path, group_garage_rows


class DashboardGroupTests(unittest.TestCase):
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
