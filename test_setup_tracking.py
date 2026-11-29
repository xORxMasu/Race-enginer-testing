import unittest
from setup_tracking import SetupTracker, setup_signature


class SetupTrackingTests(unittest.TestCase):
    def test_setup_change_detected_after_initial_baseline(self):
        tracker = SetupTracker()
        first = {"Chassis": {"Rear": {"ARB": "4"}}, "UpdateCount": 1}
        second = {"Chassis": {"Rear": {"ARB": "3"}}, "UpdateCount": 2}
        self.assertFalse(tracker.sample("VF", "Bathurst", 0, first))
        self.assertTrue(tracker.sample("VF", "Bathurst", 0, second))
        self.assertIn("ARB", tracker.report())
        self.assertIn("4 → 3", tracker.report())
        self.assertEqual(tracker.revision, 1)
        self.assertFalse(tracker.sample("VF", "Bathurst", 0, second))

    def test_update_count_alone_not_a_real_setup_change(self):
        one = {"UpdateCount": 1, "Chassis": {"Rear": {"ARB": "4"}}}
        two = {"UpdateCount": 2, "Chassis": {"Rear": {"ARB": "4"}}}
        self.assertEqual(setup_signature(one), setup_signature(two))
        tracker = SetupTracker()
        tracker.sample("VF", "Test", 0, one)
        self.assertFalse(tracker.sample("VF", "Test", 0, two))

    def test_entering_garage_with_new_hot_tire_readings_not_a_setup_change(self):
        tracker = SetupTracker()
        first = {
            "Chassis": {"Rear": {"ARB": "4"}},
            "Tires": {"LeftFront": {"ColdPressure": "150 kPa",
                                    "LastHotPressure": "165 kPa",
                                    "LastTemps": "77 C"}},
            "FuelLevel": "40 L",
        }
        garage = {
            "Chassis": {"Rear": {"ARB": "4"}},
            "Tires": {"LeftFront": {"ColdPressure": "150 kPa",
                                    "LastHotPressure": "168 kPa",
                                    "LastTemps": "86 C"}},
            "FuelLevel": "39 L",
        }
        tracker.sample("VF", "Bathurst", 0, first)
        self.assertFalse(tracker.sample("VF", "Bathurst", 0, garage))
        self.assertEqual(tracker.revision, 0)

    def test_car_or_session_switch_is_not_edit(self):
        tracker = SetupTracker()
        tracker.sample("VF", "Test", 0, {"Front": {"ARB": "3"}})
        self.assertFalse(tracker.sample("FG", "Test", 0, {"Front": {"ARB": "4"}}))
        self.assertEqual(tracker.revision, 0)

    def test_unavailable_data_does_not_erase_known_baseline(self):
        tracker = SetupTracker()
        tracker.sample("VF", "Test", 0, {"Front": {"ARB": "3"}})
        self.assertFalse(tracker.sample("VF", "Test", 0, None))
        self.assertTrue(tracker.sample("VF", "Test", 0, {"Front": {"ARB": "2"}}))


if __name__ == "__main__":
    unittest.main()
