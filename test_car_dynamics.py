import unittest
from car_dynamics import DynamicsAnalyzer, OPTIONAL_CHANNELS


def signal_sample(**extra):
    result = {
        "SessionNum": 1, "IsOnTrack": True, "OnPitRoad": False,
        "Speed": 30.0, "Throttle": 0.8, "Brake": 0.0,
        "LatAccel": 0.5, "LongAccel": 3.0, "YawRate": 0.02,
        "LFshockDefl": 0.025, "RFshockDefl": 0.030,
        "LFshockVel": 0.11, "RFshockVel": -0.2,
        "LFrideHeight": 0.050, "RFrideHeight": 0.045,
        "LRspeed": 32.4, "RRspeed": 32.1,
        "VertAccel": 9.81,
    }
    result.update(extra)
    return result


class DynamicsTests(unittest.TestCase):
    def test_missing_channels_not_fabricated(self):
        analyzer = DynamicsAnalyzer()
        for _ in range(85):
            analyzer.sample("Test car", "Test track", signal_sample(
                LFshockDefl=None, RFshockDefl=None, LFrideHeight=None,
                RFrideHeight=None, LRspeed=None, RRspeed=None
            ), available=["Speed", "LatAccel", "LongAccel"])
        observations, _ = analyzer.observations()
        self.assertFalse(any(item["category"] in ("Suspension", "Traction", "Chassis")
                             for item in observations))
        self.assertIn("SDK channels unavailable", analyzer.report())

    def test_shock_ranges_and_wheel_speed_proxy(self):
        analyzer = DynamicsAnalyzer()
        for i in range(90):
            analyzer.sample("Car", "Track", signal_sample(
                LFshockDefl=0.02 + (i % 9) * 0.002
            ), available=OPTIONAL_CHANNELS)
        observations, _ = analyzer.observations()
        shock = next(x for x in observations if x["wheel"] == "LF"
                     and x["metric"] == "shock deflection range")
        self.assertAlmostEqual(shock["value"], 16.0)
        wheel = next(x for x in observations if x["wheel"] == "LR"
                     and x["category"] == "Traction")
        self.assertAlmostEqual(wheel["value"], 8.0)
        self.assertIn("NOT available bump travel", analyzer.report())
        self.assertIn("proxy", analyzer.report())

    def test_cornering_not_misclassified_as_straight_wheel_proxy(self):
        analyzer = DynamicsAnalyzer()
        for _ in range(90):
            analyzer.sample("Car", "Track", signal_sample(LatAccel=6.0))
        observations, _ = analyzer.observations()
        self.assertFalse(any(x["category"] == "Traction" for x in observations))

    def test_pits_excluded_and_session_switch_resets(self):
        analyzer = DynamicsAnalyzer()
        for _ in range(90):
            analyzer.sample("Car", "Track", signal_sample())
        self.assertEqual(len(analyzer.samples), 90)
        self.assertFalse(analyzer.sample("Car", "Track", signal_sample(OnPitRoad=True)))
        self.assertEqual(len(analyzer.samples), 90)
        analyzer.sample("Car", "Track", signal_sample(SessionNum=2))
        self.assertEqual(len(analyzer.samples), 1)

    def test_non_finite_numbers_rejected(self):
        analyzer = DynamicsAnalyzer()
        for _ in range(90):
            analyzer.sample("Car", "Track", signal_sample(
                LFshockDefl=float("nan"), RFshockVel=float("inf")
            ))
        observations, _ = analyzer.observations()
        self.assertFalse(any(x["wheel"] == "LF" and x["metric"] == "shock deflection range"
                             for x in observations))


if __name__ == "__main__":
    unittest.main()
