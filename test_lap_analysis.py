import unittest
from lap_analysis import LapAnalyzer
from lap_time import format_lap_time


class LapTimeFormattingTests(unittest.TestCase):
    def test_common_race_time(self):
        self.assertEqual(format_lap_time(82.885), "1:22.885")
        self.assertEqual(format_lap_time(85), "1:25.000")
        self.assertEqual(format_lap_time(122.009), "2:02.009")

    def test_rounding_over_boundary(self):
        self.assertEqual(format_lap_time(59.9997), "1:00.000")

    def test_missing_values(self):
        self.assertEqual(format_lap_time(None), "—")
        self.assertEqual(format_lap_time(-1), "—")


class LapAnalyzerTests(unittest.TestCase):
    def sample(self, lap, last_time=90.0, pit=False):
        return {
            "SessionNum": 0, "Lap": lap, "LapLastLapTime": last_time,
            "IsOnTrack": not pit, "OnPitRoad": pit,
            "Speed": 45.0, "Throttle": 0.4, "Brake": 0.0,
            "LatAccel": 3.2,
        }

    def test_complete_clean_lap(self):
        analyzer = LapAnalyzer()
        analyzer.sample("VF Commodore", "Bathurst", self.sample(1))
        for _ in range(60):
            self.assertIsNone(analyzer.sample("VF Commodore", "Bathurst", self.sample(1)))
        lap = analyzer.sample("VF Commodore", "Bathurst", self.sample(2))
        self.assertEqual(lap["lap"], 1)
        self.assertEqual(lap["time"], 90)
        self.assertEqual(len(analyzer.recent), 1)

    def test_pit_lap_not_analyzed(self):
        analyzer = LapAnalyzer()
        analyzer.sample("FG Falcon", "Bathurst", self.sample(1))
        for i in range(60):
            analyzer.sample("FG Falcon", "Bathurst", self.sample(1, pit=(i == 30)))
        self.assertIsNone(analyzer.sample("FG Falcon", "Bathurst", self.sample(2)))
        self.assertFalse(analyzer.recent)

    def test_car_change_resets(self):
        analyzer = LapAnalyzer()
        analyzer.sample("VF", "Bathurst", self.sample(1))
        for _ in range(60):
            analyzer.sample("VF", "Bathurst", self.sample(1))
        analyzer.sample("VF", "Bathurst", self.sample(2))
        self.assertEqual(len(analyzer.recent), 1)
        analyzer.sample("FG", "Bathurst", self.sample(2))
        self.assertEqual(len(analyzer.recent), 0)


if __name__ == "__main__":
    unittest.main()
