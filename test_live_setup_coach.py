"""Continuous-live coaching behavior using synthetic iRacing SDK frames."""
import unittest

from auto_corner import CornerAnalyzer
from setup_plan import SetupPlan
from live_setup_coach import live_coaching_status
from test_auto_corner import sample


class LiveCoachTests(unittest.TestCase):
    def test_while_driving_shows_live_progress_not_offline_simulator(self):
        corners = CornerAnalyzer()
        plan = SetupPlan()
        plan.reset_identity(("v8supercars holden2014", "roadatlanta full", 0))
        for i in range(80):
            corners.sample("Holden VF Commodore", "roadatlanta full", sample(51, i, 0))
        msg = live_coaching_status(
            "v8supercars holden2014",
            {"IsOnTrack": True, "OnPitRoad": False, "LapDistPct": .39},
            corners, plan
        )
        self.assertIn("ON TRACK", msg)
        self.assertIn("39.0%", msg)
        self.assertIn("0/3", msg)
        self.assertNotIn("simulat", msg.lower())

    def test_garage_retains_findings_without_lap_restart(self):
        corners = CornerAnalyzer()
        plan = SetupPlan()
        plan.reset_identity(("v8supercars holden2014", "roadatlanta full", 0))
        plan.pinned_findings = [{"setting": "Rear traction", "laps": 3, "votes": 3}]
        msg = live_coaching_status(
            "v8supercars holden2014", {"IsOnTrack": False},
            corners, plan
        )
        self.assertIn("GARAGE", msg)
        self.assertIn("retained", msg)

    def test_unsupported_car_is_explicit(self):
        msg = live_coaching_status(
            "porsche gt3", {"IsOnTrack": True}, CornerAnalyzer(), SetupPlan()
        )
        self.assertIn("Unsupported car", msg)

    def test_live_braking_phase_is_observable(self):
        msg = live_coaching_status(
            "v8supercars holden2014",
            {"IsOnTrack": True, "OnPitRoad": False, "LatAccel": 4.0,
             "Speed": 35.0, "Brake": .45, "Throttle": .0},
            CornerAnalyzer(), SetupPlan()
        )
        self.assertIn("Braking / corner entry observed", msg)

    def test_live_throttle_exit_phase(self):
        msg = live_coaching_status(
            "v8supercars holden2014",
            {"IsOnTrack": True, "OnPitRoad": False, "LatAccel": -4.0,
             "Speed": 35.0, "Brake": .0, "Throttle": .70},
            CornerAnalyzer(), SetupPlan()
        )
        self.assertIn("On-throttle corner exit observed", msg)

    def test_missing_telemetry_is_safe(self):
        msg = live_coaching_status(
            "v8supercars ford2014", {}, CornerAnalyzer(), SetupPlan()
        )
        self.assertIn("0.0%", msg)

    def test_comparison_progress_requires_only_two_new_laps(self):
        plan = SetupPlan()
        plan.pending_new_laps = True
        plan.clean_laps_since_change = 1
        msg = live_coaching_status(
            "v8supercars holden2014", {"IsOnTrack": True},
            CornerAnalyzer(), plan
        )
        self.assertIn("(1/2)", msg)


if __name__ == "__main__":
    unittest.main()
