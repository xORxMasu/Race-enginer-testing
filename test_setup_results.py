import unittest
from setup_results import results_report


class ResultsTests(unittest.TestCase):
    def test_no_bogus_gain_without_baseline(self):
        report = results_report([], [{"time": 91.2}], [("Rear/ARB", "4", "3")])
        self.assertIn("No valid baseline laps", report)
        self.assertIn("INSUFFICIENT EVIDENCE", report)
        self.assertNotIn("MEASURED LAP-TIME COMPARISON", report)

    def test_valid_comparison_displays_measured_delta(self):
        report = results_report(
            [{"time": 90.0}, {"time": 90.4}],
            [{"time": 89.8}, {"time": 90.0}],
            [("Chassis/Rear/ARB", "4", "3")],
        )
        self.assertIn("Chassis/Rear/ARB: 4", report)
        self.assertIn("After - before average: -0.300s", report)
        self.assertIn("Faster on average", report)
        self.assertIn("fuel load", report)

    def test_invalid_lap_times_ignored(self):
        report = results_report(
            [{"time": float("nan")}, {"time": 91.0}],
            [{"time": float("inf")}, {"time": -1}, {"time": 90.0}],
        )
        self.assertIn("Clean laps: 1", report)
        self.assertIn("INSUFFICIENT EVIDENCE", report)


if __name__ == "__main__":
    unittest.main()
