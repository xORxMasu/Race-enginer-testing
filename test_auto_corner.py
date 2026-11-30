import unittest
from auto_corner import CornerAnalyzer, detect_corners


def sample(lap, i, clock_offset, unstable=True, pit=False, session=0):
    pct = i / 200
    active = 0.20 <= pct <= 0.32
    return {
        "SessionNum": session,
        "Lap": lap, "LapDistPct": pct,
        "SessionTime": clock_offset + i * 0.1,
        "Speed": 28.0,
        "SteeringWheelAngle": (0.24 if i % 2 == 0 else -0.03)
                              if active and unstable else 0.2,
        "YawRate": 0.25 if active else 0.01,
        "LatAccel": 4.2 if active else 0.3,
        "Throttle": 0.8, "Brake": 0.0,
        "IsOnTrack": not pit, "OnPitRoad": pit,
    }


def drive(analyzer, lap, start, unstable=True, pit_sample=None):
    for i in range(200):
        analyzer.sample("Holden VF Commodore", "Test Track", sample(
            lap, i, start, unstable, pit=(pit_sample == i),
        ))
    return analyzer.sample(
        "Holden VF Commodore", "Test Track",
        {**sample(lap + 1, 0, start + 20), "SessionTime": start + 20},
    )


class CornerTests(unittest.TestCase):
    def test_sustained_turns_are_recognized(self):
        samples = [sample(1, i, 0) for i in range(200)]
        corners = detect_corners([{
            "pct": x["LapDistPct"], "t": x["SessionTime"],
            "speed": x["Speed"], "steer": x["SteeringWheelAngle"],
            "lat": x["LatAccel"], "brake": x["Brake"],
            "throttle": x["Throttle"],
        } for x in samples])
        self.assertEqual(len(corners), 1)
        self.assertGreater(corners[0]["exit_corrections"], 2)

    def test_two_laps_create_automatic_plan(self):
        a = CornerAnalyzer()
        drive(a, 1, 0)
        self.assertEqual(len(a.recent), 1)
        drive(a, 2, 20)
        findings, _ = a.findings()
        self.assertTrue(findings)
        self.assertEqual(findings[0]["setting"], "Rear traction")
        self.assertIn("TEST ORDER", a.plan())
        self.assertNotIn("Understeer diagnosed", a.plan())

    def test_one_lap_not_enough_for_adjustment(self):
        a = CornerAnalyzer()
        drive(a, 1, 0)
        self.assertFalse(a.findings()[0])

    def test_midcorner_corrections_can_flag_front_arb_review(self):
        analyzer = CornerAnalyzer()
        for lap in (1, 2):
            base = (lap - 1) * 20
            for i in range(200):
                vals = sample(lap, i, base)
                vals["Throttle"] = 0.3
                analyzer.sample("Holden VF Commodore", "Test Track", vals)
            analyzer.sample("Holden VF Commodore", "Test Track",
                            sample(lap + 1, 0, base + 20))
        findings, _ = analyzer.findings()
        self.assertTrue(any(f["setting"] == "Front grip" for f in findings))

    def test_new_setup_baseline_clears_previous_findings(self):
        analyzer = CornerAnalyzer()
        drive(analyzer, 1, 0)
        drive(analyzer, 2, 20)
        self.assertTrue(analyzer.findings()[0])
        analyzer.new_setup_baseline()
        self.assertFalse(analyzer.findings()[0])
        self.assertIn("setup", analyzer.last_note.lower())

    def test_incident_changing_lap_rejected(self):
        a = CornerAnalyzer()
        for i in range(200):
            values = sample(1, i, 0)
            values["PlayerCarMyIncidentCount"] = 0 if i < 120 else 1
            values["PlayerTrackSurface"] = 3
            a.sample("Holden VF Commodore", "Test Track", values)
        a.sample("Holden VF Commodore", "Test Track", sample(2, 0, 20))
        self.assertEqual(len(a.recent), 0)
        self.assertIn("Incident count changed", a.last_note)

    def test_surface_offtrack_rejects_lap(self):
        a = CornerAnalyzer()
        for i in range(200):
            values = sample(1, i, 0)
            values["PlayerTrackSurface"] = 0 if i == 100 else 3
            a.sample("Holden VF Commodore", "Test Track", values)
        a.sample("Holden VF Commodore", "Test Track", sample(2, 0, 20))
        self.assertEqual(len(a.recent), 0)

    def test_pit_lap_rejected(self):
        a = CornerAnalyzer()
        drive(a, 1, 0, pit_sample=130)
        self.assertFalse(a.recent)

    def test_car_change_discards_previous_reference(self):
        a = CornerAnalyzer()
        drive(a, 1, 0)
        a.sample("Ford FG Falcon", "Test Track", sample(1, 10, 0))
        self.assertFalse(a.recent)


if __name__ == "__main__":
    unittest.main()
