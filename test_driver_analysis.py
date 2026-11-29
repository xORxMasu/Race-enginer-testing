import unittest
from driver_analysis import driver_report


class DriverAnalysisTests(unittest.TestCase):
    def test_no_clean_lap_uses_no_fabricated_numbers(self):
        text = driver_report([], [], [], "Ford FG Falcon", "Mount Panorama")
        self.assertIn("No clean, complete lap data", text)
        self.assertIn("Ford FG Falcon", text)
        self.assertNotIn("FOCUS: Sector 1", text)

    def test_lap_consistency_and_pedal_coaching_from_real_samples(self):
        laps = [
            {"lap": 2, "time": 90.0, "pedal_overlap_pct": 6.0, "hard_brake_pct": 12},
            {"lap": 3, "time": 95.0, "pedal_overlap_pct": 7.0, "hard_brake_pct": 10},
            {"lap": 4, "time": 93.0, "pedal_overlap_pct": 8.0, "hard_brake_pct": 15},
        ]
        text = driver_report(laps, [], [], "Holden VF Commodore", "Test Track")
        self.assertIn("Clean laps: 3", text)
        self.assertIn("Best: 1:30", text)
        self.assertIn("large lap-time variation", text)
        self.assertIn("Average overlap: 7.0%", text)
        self.assertIn("15.0%", text)

    def test_official_sector_comparison_finds_largest_loss(self):
        laps = [
            {"lap": 1, "time": 90.0, "pedal_overlap_pct": 0.2},
            {"lap": 2, "time": 90.7, "pedal_overlap_pct": 0.3},
        ]
        sectors = [
            {"lap": 1, "time": 90.0, "sector_times": [30.0, 30.0, 30.0], "sector_starts": [0.0, 0.3, 0.6, 1.0]},
            {"lap": 2, "time": 90.7, "sector_times": [30.1, 30.5, 30.1], "sector_starts": [0.0, 0.3, 0.6, 1.0]},
        ]
        text = driver_report(laps, sectors)
        self.assertIn("See Track Guide for the full sector-by-sector timeline.", text)
        self.assertIn("FOCUS: Sector 2", text)
        self.assertIn("interpolated", text)

    def test_repeated_corner_evidence_is_labeled_observational(self):
        laps = [{"lap": 2, "time": 91.0, "pedal_overlap_pct": 1.0}]
        findings = [{"pct": 37.5, "votes": 2, "laps": 3, "signal": "Steering adjustments on exit"}]
        text = driver_report(laps, [], findings)
        self.assertIn("37.5% of lap", text)
        self.assertIn("2/3 clean laps", text)
        self.assertIn("not proof of oversteer", text)

    def test_invalid_timings_are_not_counted(self):
        laps = [{"time": float("nan")}, {"time": 12}, {"time": 91.2, "pedal_overlap_pct": 2}]
        text = driver_report(laps)
        self.assertIn("Clean laps: 1", text)


if __name__ == "__main__":
    unittest.main()
