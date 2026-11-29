import unittest
from position_comparison import PositionComparison


def make_sample(lap, pct, clock, last=90, pit=False, session=0):
    return {
        "Lap": lap, "LapDistPct": pct, "SessionTime": clock,
        "LapLastLapTime": last, "SessionNum": session,
        "OnPitRoad": pit, "IsOnTrack": not pit,
        "Speed": 38.0, "Brake": 0.0,
    }


def finish_lap(analyzer, lap, start_clock, duration=90, pit_at=None):
    for i in range(100):
        analyzer.sample("Holden VF", "Bathurst", make_sample(
            lap, i / 100, start_clock + duration * i / 100,
            last=duration, pit=(pit_at == i)
        ))
    return analyzer.sample(
        "Holden VF", "Bathurst",
        make_sample(lap + 1, 0.0, start_clock + duration, last=duration)
    )


class PositionComparisonTests(unittest.TestCase):
    def test_compare_two_complete_laps(self):
        a = PositionComparison()
        a.sample("Holden VF", "Bathurst", make_sample(1, 0, 0))
        first = finish_lap(a, 1, 0, duration=90)
        self.assertEqual(len(first["quarter_times"]), 4)
        second = finish_lap(a, 2, 90, duration=92)
        self.assertIsNotNone(second)
        self.assertEqual(len(a.laps), 2)
        self.assertIn("Latest: 1:32.000", a.report())
        self.assertIn("Most time lost:", a.report())

    def test_reject_pit_lap(self):
        a = PositionComparison()
        a.sample("Holden VF", "Bathurst", make_sample(1, 0, 0))
        self.assertIsNone(finish_lap(a, 1, 0, pit_at=40))
        self.assertFalse(a.laps)

    def test_reject_partial_lap(self):
        a = PositionComparison()
        a.sample("Holden VF", "Bathurst", make_sample(1, 0.5, 45))
        for i in range(50, 100):
            a.sample("Holden VF", "Bathurst", make_sample(1, i/100, 90*i/100))
        self.assertIsNone(a.sample("Holden VF", "Bathurst", make_sample(2, 0, 90)))
        self.assertFalse(a.laps)

    def test_switch_track_clears_reference(self):
        a = PositionComparison()
        a.sample("Holden VF", "Bathurst", make_sample(1, 0, 0))
        finish_lap(a, 1, 0)
        a.sample("Holden VF", "Phillip Island", make_sample(1, 0, 0))
        self.assertFalse(a.laps)


if __name__ == "__main__":
    unittest.main()
