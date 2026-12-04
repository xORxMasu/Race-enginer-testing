"""Offline builder contract tests. All legal garage values here are synthetic."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from offline_setup_builder import build_candidate, build_from_export, load_legal_profile
from test_iracing_setup_export import SYNTHETIC
from iracing_setup_export import parse_export

CAR = "v8supercars holden2014"
BASE = {
    "Chassis": {
        "Front": {"ARBArmSetting": "2", "BrakePressureBias": "53.9%"},
        "Rear": {"ARBArmSetting": "3"},
        "LeftFront": {"SpringRate": "743 lbs/in", "RideHeight": "4.43 in"},
    },
    "Tires": {"LeftFront": {"ColdPressure": "20.5 psi",
                            "LastHotPressure": "23.4 psi"}},
}

def verified(path, values, *, origin="user_verified_current_open_garage"):
    return {"path": path, "values": values, "origin": origin}

OPTIONS = [
    verified(["Chassis", "Front", "ARBArmSetting"], ["1", "2", "3"]),
    verified(["Chassis", "Front", "BrakePressureBias"],
             ["53.5%", "53.9%", "54.3%"]),
    verified(["Chassis", "Rear", "ARBArmSetting"], ["2", "3", "4"]),
]

DIRECTIONS = {
    ("Chassis", "Front", "ARBArmSetting"): "numeric_increase_stiffens",
    ("Chassis", "Rear", "ARBArmSetting"): "numeric_increase_stiffens",
}

class OfflineBuilderTests(unittest.TestCase):
    def test_no_verified_options_preserves_all_baseline_values(self):
        old = copy.deepcopy(BASE)
        result = build_candidate(BASE, car=CAR, track="roadatlanta full",
                                 supported_topics=["rear_traction"], open_setup=True)
        self.assertEqual(result["status"], "legal_garage_profile_required")
        self.assertEqual(result["candidate_setup"], old)
        self.assertEqual(BASE, old)
        self.assertFalse(result["changes"])

    def test_legal_brake_bias_one_step_when_supported(self):
        result = build_candidate(
            BASE, car=CAR, options=OPTIONS, open_setup=True, goal="stable",
            supported_topics=["braking_stability"])
        self.assertEqual(result["changes"][0]["proposed"], "54.3%")
        self.assertEqual(result["status"], "one_legal_step_trial_needs_track_validation")
        self.assertEqual(result["candidate_setup"]["Chassis"]["Front"]["BrakePressureBias"], "54.3%")
        self.assertEqual(result["candidate_setup"]["Chassis"]["LeftFront"]["RideHeight"], "4.43 in")

    def test_never_infer_arb_arm_stiffness_direction(self):
        result = build_candidate(BASE, car=CAR, options=OPTIONS,
                                 open_setup=True, supported_topics=["rear_traction"])
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["status"], "no_directionally_verified_candidate")

    def test_certified_arb_direction_one_adjacent_step(self):
        result = build_candidate(
            BASE, car=CAR, options=OPTIONS, open_setup=True,
            verified_directions=DIRECTIONS,
            supported_topics=["rear_traction"])
        self.assertEqual(result["changes"][0]["proposed"], "2")
        self.assertEqual(result["candidate_setup"]["Chassis"]["Rear"]["ARBArmSetting"], "2")
        self.assertEqual(result["candidate_setup"]["Chassis"]["Front"]["ARBArmSetting"], "2")

    def test_weak_or_absent_handling_evidence_never_generates_numerics(self):
        result = build_candidate(BASE, car=CAR, options=OPTIONS,
                                 open_setup=True, supported_topics=None)
        self.assertEqual(result["status"], "baseline_ready_needs_handling_evidence")
        self.assertEqual(result["changes"], [])

    def test_fixed_session_blocks_all_numerical_trials(self):
        result = build_candidate(
            BASE, car=CAR, options=OPTIONS, open_setup=False,
            supported_topics=["braking_stability"])
        self.assertEqual(result["status"], "locked_or_unverified_session")
        self.assertFalse(result["changes"])

    def test_wrong_origin_or_wrong_current_value_rejected(self):
        options = [
            verified(["Chassis", "Front", "BrakePressureBias"], ["54%", "55%"]),
            verified(["Chassis", "Front", "ARBArmSetting"], ["1", "2", "3"],
                     origin="synthetic_simulation"),
        ]
        result = build_candidate(
            BASE, car=CAR, options=options, open_setup=True,
            supported_topics=["braking_stability", "front_grip"],
            verified_directions=DIRECTIONS)
        self.assertEqual(result["verified_controls"], 0)
        self.assertEqual(result["changes"], [])

    def test_read_only_readouts_never_changed(self):
        options = [verified(
            ["Chassis", "LeftFront", "RideHeight"], ["4.30 in", "4.43 in", "4.50 in"])]
        result = build_candidate(
            BASE, car=CAR, options=options, open_setup=True,
            supported_topics=["front_grip"])
        self.assertFalse(result["changes"])
        self.assertEqual(result["verified_controls"], 0)

    def test_different_car_blocked(self):
        result = build_candidate(
            BASE, car="gt3 ferrari 488", options=OPTIONS, open_setup=True,
            supported_topics=["braking_stability"])
        self.assertFalse(result["car_supported"])
        self.assertFalse(result["changes"])

    def test_malformed_option_values_not_used_for_numeric_change(self):
        options = [verified(["Chassis", "Front", "BrakePressureBias"],
                            ["53.5%", "53.9%", "fast"])]
        result = build_candidate(
            BASE, car=CAR, options=options, open_setup=True,
            supported_topics=["braking_stability"])
        self.assertFalse(result["changes"])

    def test_exact_native_html_export_works_without_user_driving(self):
        doc = parse_export(SYNTHETIC)
        result = build_from_export(doc, supported_topics=None, open_setup=False)
        self.assertTrue(result["car_supported"])
        self.assertEqual(result["candidate_setup"], doc["setup"])
        self.assertFalse(result["changes"])

    def test_live_candidate_checks_exact_car_track_and_session(self):
        from offline_setup_builder import current_session_plan
        profile = {
            "car_id": "holden_vf_2014",
            "track": "roadatlanta full",
            "session_num": 7,
            "session_open": True,
            "verified_current_session": True,
            "options": OPTIONS,
        }
        findings = [{
            "setting": "Braking stability", "laps": 3, "votes": 3,
            "signal": "Repeated entry corrections", "pct": 22,
        }]
        good = current_session_plan(
            BASE, car=CAR, track="roadatlanta full", session_num=7,
            profile=profile, findings=findings, in_garage=True, goal="stable"
        )
        self.assertTrue(good["live_profile_matched"])
        self.assertEqual(good["changes"][0]["proposed"], "54.3%")
        for track, session, in_garage in (
            ("different track", 7, True),
            ("roadatlanta full", 8, True),
            ("roadatlanta full", 7, False),
        ):
            bad = current_session_plan(
                BASE, car=CAR, track=track, session_num=session,
                profile=profile, findings=findings, in_garage=in_garage,
            )
            self.assertFalse(bad["live_profile_matched"])
            self.assertFalse(bad["changes"])

    def test_two_lap_live_evidence_does_not_authorize_adjustment(self):
        from offline_setup_builder import current_session_plan
        profile = {
            "car_id": "holden_vf_2014", "track": "roadatlanta full",
            "session_num": 7, "session_open": True,
            "verified_current_session": True, "options": OPTIONS,
        }
        bad = current_session_plan(
            BASE, car=CAR, track="roadatlanta full", session_num=7,
            profile=profile, findings=[{
                "setting": "Braking stability", "laps": 2, "votes": 2,
            }], in_garage=True
        )
        self.assertFalse(bad["changes"])

    def test_profile_json_can_be_read_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "options.json"
            file.write_text(json.dumps({"options": OPTIONS}), encoding="utf-8")
            self.assertEqual(len(load_legal_profile(file)["options"]), 3)


if __name__ == "__main__":
    unittest.main()
