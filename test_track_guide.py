import unittest
from track_guide import guide_data, guide_report


class TrackGuideTests(unittest.TestCase):
    def test_no_connection_shows_no_invented_sectors(self):
        data = guide_data()
        self.assertEqual(data["name"], "Waiting for iRacing")
        self.assertEqual(data["sections"], [])
        text = guide_report(data)
        self.assertIn("not currently available", text)
        self.assertNotIn("Sector 1   ", text)

    def test_real_sdk_track_metadata_and_boundaries(self):
        weekend = {
            "TrackDisplayName": "Example Speedway", "TrackConfigName": "Road",
            "TrackLength": "3.400 km", "TrackNumTurns": 9,
            "TrackCity": "Example City", "TrackCountry": "US",
        }
        splits = {"Sectors": [
            {"SectorStartPct": 0.0},
            {"SectorStartPct": 0.25},
            {"SectorStartPct": 0.68},
        ]}
        data = guide_data(weekend, splits, live_pct=0.42)
        self.assertEqual(data["name"], "Example Speedway")
        self.assertEqual(data["turns"], 9)
        self.assertEqual(len(data["sections"]), 3)
        self.assertEqual(data["sections"][1]["start_pct"], 25)
        self.assertEqual(data["sections"][1]["end_pct"], 68)
        self.assertEqual(data["live_pct"], 42)
        self.assertIn("3.400 km", guide_report(data))

    def test_latest_sector_loss_and_matching_reference(self):
        splits = {"Sectors": [
            {"SectorStartPct": 0.0}, {"SectorStartPct": 0.5}
        ]}
        starts = [0.0, 0.5, 1.0]
        laps = [
            {"time": 80, "sector_starts": starts, "sector_times": [40, 40]},
            {"time": 81, "sector_starts": starts, "sector_times": [40.2, 40.8]},
        ]
        data = guide_data({}, splits, laps)
        self.assertAlmostEqual(data["sections"][1]["gap"], 0.8)
        self.assertIn("STUDY SECTOR 2", guide_report(data))

    def test_changed_boundaries_do_not_mix_laps(self):
        splits = {"Sectors": [
            {"SectorStartPct": 0.0}, {"SectorStartPct": 0.5}
        ]}
        laps = [
            {"time": 80, "sector_starts": [0, 0.4, 1], "sector_times": [40, 40]},
            {"time": 81, "sector_starts": [0, 0.5, 1], "sector_times": [40, 41]},
        ]
        data = guide_data({}, splits, laps)
        self.assertTrue(all(s["gap"] is None for s in data["sections"]))

    def test_corner_evidence_not_claimed_as_turn_name(self):
        data = guide_data(corners=[
            {"pct": 34.6, "signal": "Repeated exit steering corrections",
             "votes": 2, "laps": 3}
        ])
        text = guide_report(data)
        self.assertIn("Near 34.6% lap", text)
        self.assertIn("approximate", text)
        self.assertNotIn("Turn 4", text)

    def test_invalid_sector_metadata_is_not_fabricated(self):
        data = guide_data({"TrackNumTurns": "unknown"}, {
            "Sectors": [{"SectorStartPct": 0.3}]
        })
        self.assertIsNone(data["turns"])
        self.assertEqual(data["sections"], [])


if __name__ == "__main__":
    unittest.main()
