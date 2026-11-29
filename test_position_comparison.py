import unittest
from position_comparison import PositionComparison, extract_sectors

SECTORS = {"Sectors": [
    {"SectorNum": 0, "SectorStartPct": 0.0},
    {"SectorNum": 1, "SectorStartPct": 0.3},
    {"SectorNum": 2, "SectorStartPct": 0.67},
]}


def data(lap, pct, clock, last=90, pit=False):
    return {
        "Lap": lap, "LapDistPct": pct, "SessionTime": clock,
        "LapLastLapTime": last, "SessionNum": 0,
        "OnPitRoad": pit, "IsOnTrack": not pit,
        "Speed": 38.0, "Brake": 0.0,
    }


def drive(a, lap, start_clock, duration=90, pit=False):
    first_index = 2 if a.lap == lap and a.samples else 0
    for i in range(first_index, 100):
        a.sample("VF", "Bathurst", data(
            lap, i / 100, start_clock + duration * i / 100,
            pit=(pit and i == 40)), SECTORS)
    a.sample("VF", "Bathurst", data(
        lap + 1, 0, start_clock + duration, last=85), SECTORS)
    return a.sample("VF", "Bathurst", data(
        lap + 1, 0.015, start_clock + duration + 1.5, last=duration), SECTORS)


class PositionComparisonTests(unittest.TestCase):
    def test_reads_real_sector_starts(self):
        self.assertEqual(extract_sectors(SECTORS), [0, 0.3, 0.67, 1])
        self.assertEqual(extract_sectors({}), [])

    def test_two_laps_use_three_real_sectors(self):
        a = PositionComparison()
        drive(a, 1, 0, duration=90)
        self.assertEqual(len(a.laps), 1)
        drive(a, 2, 90, duration=92)
        self.assertEqual(len(a.laps), 2)
        self.assertEqual(len(a.laps[-1]["sector_times"]), 3)
        self.assertIn("Sector 3", a.report())
        self.assertIn("1:32.000", a.report())
        self.assertNotIn("25-50%", a.report())

    def test_reject_stale_time(self):
        a = PositionComparison()
        for i in range(100):
            a.sample("VF", "Bathurst", data(1, i / 100, i * 0.9), SECTORS)
        a.sample("VF", "Bathurst", data(2, 0, 90, last=80), SECTORS)
        a.sample("VF", "Bathurst", data(2, 0.015, 91.5, last=85), SECTORS)
        self.assertEqual(len(a.laps), 0)
        self.assertIn("disagree", a.last_note)

    def test_reject_pit_lap(self):
        a = PositionComparison()
        drive(a, 1, 0, duration=90, pit=True)
        self.assertFalse(a.laps)

    def test_reject_without_sector_info(self):
        a = PositionComparison()
        for i in range(100):
            a.sample("VF", "Bathurst", data(1, i / 100, i * 0.9), None)
        a.sample("VF", "Bathurst", data(2, 0, 90), None)
        self.assertFalse(a.laps)
        self.assertIn("unavailable", a.report())


if __name__ == "__main__":
    unittest.main()
