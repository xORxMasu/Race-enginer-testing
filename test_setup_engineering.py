"""Deterministic, synthetic proof of offline garage engineering calculations.

Does NOT certify Holden dimensions, legal options or real-world pace.
"""
import copy
import math
import unittest

from setup_engineering import (
    LBF_IN_TO_N_M, engineering_metrics, static_garage_metrics, parse_spring_n_m,
    validate_vehicle_parameters, what_if_trials, readable_engineering_report,
    run_offline_export,
)
from test_iracing_setup_export import SYNTHETIC
from iracing_setup_export import parse_export

CAR = "v8supercars holden2014"
TRACK = "roadatlanta full"
BASELINE = {
    "Chassis": {
        "Front": {"ARBArmSetting": "1", "BrakePressureBias": "53.9%"},
        "Rear": {"ARBArmSetting": "2", "WingSetting": "22.5 deg"},
        "LeftFront": {"SpringRate": "743 lbs/in", "RideHeight": "4.43 in"},
        "RightFront": {"SpringRate": "743 lbs/in"},
        "LeftRear": {"SpringRate": "629 lbs/in"},
        "RightRear": {"SpringRate": "629 lbs/in"},
    },
    "Tires": {"LeftFront": {"LastHotPressure": "23.4 psi"}},
}
PARAMETERS = {
    "source": "SYNTHETIC TEST DIMENSIONS NOT ACTUAL HOLDEN VF",
    "sprung_mass_kg": 1350.0,
    "front_sprung_fraction": 0.52,
    "front_motion_ratio": 0.75,
    "rear_motion_ratio": 0.8,
    "front_track_m": 1.6,
    "rear_track_m": 1.6,
    "wheelbase_m": 2.6,
    "cg_height_m": 0.5,
}
OPTIONS = [
    {
        "path": ["Chassis", "Front", "ARBArmSetting"],
        "values": ["0", "1", "2"], "stiffness_direction": "numeric_increase_stiffens",
        "origin": "user_verified_current_open_garage",
    },
    {
        "path": ["Chassis", "Rear", "ARBArmSetting"],
        "values": ["1", "2", "3"], "stiffness_direction": "numeric_increase_stiffens",
        "origin": "user_verified_current_open_garage",
    },
    {
        "path": ["Chassis", "Front", "BrakePressureBias"],
        "values": ["53.5%", "53.9%", "54.3%"],
        "bias_direction": "numeric_increase_front",
        "origin": "user_verified_current_open_garage",
    },
]
for sec, base, choices in (
    ("LeftFront", 743, ["700 lbs/in", "743 lbs/in", "780 lbs/in"]),
    ("RightFront", 743, ["700 lbs/in", "743 lbs/in", "780 lbs/in"]),
    ("LeftRear", 629, ["600 lbs/in", "629 lbs/in", "660 lbs/in"]),
    ("RightRear", 629, ["600 lbs/in", "629 lbs/in", "660 lbs/in"]),
):
    OPTIONS.append({
        "path": ["Chassis", sec, "SpringRate"],
        "values": choices, "origin": "user_verified_current_open_garage",
    })

PROFILE = {
    "car_id": "holden_vf_2014", "track": TRACK,
    "session_num": 7, "verified_current_session": True,
    "session_open": True, "options": OPTIONS,
}


class EngineeringPhysicsTests(unittest.TestCase):
    def test_known_unit_conversion_and_no_auto_units(self):
        self.assertAlmostEqual(parse_spring_n_m("743 lbs/in"),
                               743 * LBF_IN_TO_N_M)
        self.assertAlmostEqual(parse_spring_n_m("100 N/mm"), 100000.0)
        self.assertAlmostEqual(parse_spring_n_m("200000 N/m"), 200000.0)
        for value in ("743", "-743 lbs/in", "0 lbs/in",
                      "743 lb", "unknown", "10 kg/mm", "100 psi"):
            self.assertIsNone(parse_spring_n_m(value))

    def test_static_chassis_metrics_derive_only_from_four_exported_wheels(self):
        snapshot = copy.deepcopy(BASELINE)
        snapshot["Chassis"]["LeftFront"]["CornerWeight"] = "800 lbs"
        snapshot["Chassis"]["RightFront"]["CornerWeight"] = "820 lbs"
        snapshot["Chassis"]["LeftRear"]["CornerWeight"] = "760 lbs"
        snapshot["Chassis"]["RightRear"]["CornerWeight"] = "780 lbs"
        snapshot["Chassis"]["Front"]["NoseWeight"] = "51.2%"
        snapshot["Chassis"]["Front"]["CrossWeight"] = "50.0%"
        for section, height in (
            ("LeftFront", "4.4 in"), ("RightFront", "4.5 in"),
            ("LeftRear", "5.1 in"), ("RightRear", "5.2 in"),
        ):
            snapshot["Chassis"][section]["RideHeight"] = height
        snapshot["Tires"]["RightFront"] = {"LastHotPressure": "22.2 psi"}
        snapshot["Tires"]["LeftRear"] = {"LastHotPressure": "24.0 psi"}
        snapshot["Tires"]["RightRear"] = {"LastHotPressure": "23.0 psi"}
        metric = static_garage_metrics(snapshot)
        self.assertAlmostEqual(metric["total_static_weight_lbs"], 3160)
        self.assertAlmostEqual(metric["static_front_weight_pct_from_corners"], 51.27)
        self.assertEqual(metric["lf_rr_diagonal_weight_pct"], 50.0)
        self.assertEqual(metric["front_weight_disagreement_pct_points"], 0.07)
        self.assertEqual(metric["static_rear_minus_front_ride_height_in"], 0.7)
        self.assertEqual(metric["hot_pressure_left_minus_right_psi"]["front"], 1.2)
        self.assertEqual(metric["hot_pressure_left_minus_right_psi"]["rear"], 1.0)
        self.assertEqual(metric["export_brake_bias_pct"], 53.9)

    def test_missing_corner_weight_never_fabricates_total_mass(self):
        snapshot = copy.deepcopy(BASELINE)
        snapshot["Chassis"]["LeftFront"]["CornerWeight"] = "800 lbs"
        metric = static_garage_metrics(snapshot)
        self.assertIsNone(metric["total_static_weight_lbs"])
        self.assertIsNone(metric["static_front_weight_pct_from_corners"])
        self.assertIsNone(metric["static_rear_minus_front_ride_height_in"])

    def test_baseline_real_math_without_guessing_vehicle_dimensions(self):
        result = engineering_metrics(BASELINE)
        self.assertAlmostEqual(
            result["spring_rate_share_front_pct"], round(
                100 * 743 / (743 + 629), 2
            )
        )
        self.assertEqual(result["ride_frequency_hz"], {})
        self.assertEqual(result["spring_only_roll_stiffness_nm_per_rad"], {})
        self.assertIsNone(result["front_normal_load_fraction_at_1g_braking"])
        self.assertIn("sprung_mass_kg", result["missing_inputs"])
        self.assertIsNone(result["parameter_source"])

    def test_spring_sensitivity_does_not_invent_garage_options(self):
        metrics = engineering_metrics(BASELINE)
        sensitivity = metrics["theoretical_spring_sensitivity"]
        self.assertIn("front_minus_5pct", sensitivity)
        self.assertLess(
            sensitivity["front_minus_5pct"]["front_raw_rate_share_pct"],
            metrics["spring_rate_share_front_pct"],
        )
        self.assertGreater(
            sensitivity["front_plus_5pct"]["front_raw_rate_share_pct"],
            metrics["spring_rate_share_front_pct"],
        )
        self.assertTrue(all(
            not entry["known_legal_garage_setting"]
            and entry["predicted_lap_time_s"] is None
            for entry in sensitivity.values()
        ))

    def test_optional_sourced_physical_model_calculates_frequency_and_roll(self):
        result = engineering_metrics(BASELINE, PARAMETERS)
        front_kwheel = 743 * LBF_IN_TO_N_M * .75**2
        mass_front_corner = 1350 * .52 / 2
        expected_hz = math.sqrt(front_kwheel / mass_front_corner) / (2 * math.pi)
        self.assertAlmostEqual(
            result["ride_frequency_hz"]["front"], expected_hz, places=3
        )
        self.assertAlmostEqual(
            result["front_normal_load_fraction_at_1g_braking"],
            .52 + .5 / 2.6, places=3
        )
        self.assertGreater(
            result["spring_only_roll_stiffness_nm_per_rad"]["front"], 0
        )
        self.assertIsNotNone(result["spring_only_roll_front_share_pct"])

    def test_incomplete_spring_axle_does_not_invent_opposite_side(self):
        partial = copy.deepcopy(BASELINE)
        del partial["Chassis"]["RightRear"]
        result = engineering_metrics(partial, PARAMETERS)
        self.assertIsNone(result["spring_rate_share_front_pct"])
        self.assertNotIn("rear", result["ride_frequency_hz"])
        self.assertIn("rear_left_and_right_spring_rates", result["missing_inputs"])

    def test_parameters_require_source_and_physical_bounds(self):
        with self.assertRaises(ValueError):
            validate_vehicle_parameters({"sprung_mass_kg": 1350})
        with self.assertRaises(ValueError):
            validate_vehicle_parameters({"source": "invented", "cg_height_m": 5.0})
        with self.assertRaises(ValueError):
            validate_vehicle_parameters({"source": "source", "unknown": 3.0})
        with self.assertRaises(ValueError):
            validate_vehicle_parameters({
                "source": "source", "front_sprung_fraction": True,
            })

    def test_synthetic_dimensions_have_no_car_performance_claim(self):
        report = what_if_trials(BASELINE, car=CAR, track=TRACK,
                                vehicle_parameters=PARAMETERS)
        self.assertFalse(report["safe_to_apply_without_live_validation"])
        self.assertFalse(report["automatic_sto_file_supported"])
        self.assertIn("heuristic", " ".join(report["warnings"]))
        self.assertNotIn("lap_gain", str(report["physics"]))


class EngineeringCandidateTests(unittest.TestCase):
    def test_no_verified_profile_no_values_or_targets(self):
        report = what_if_trials(BASELINE, car=CAR, track=TRACK)
        self.assertEqual(report["verified_options_in_saved_profile"], 0)
        self.assertFalse(report["what_if_trials"])
        self.assertIn("Raw front spring-rate share",
                      readable_engineering_report(report))
        self.assertEqual(BASELINE["Chassis"]["Front"]["BrakePressureBias"], "53.9%")

    def test_mismatched_profile_never_authorizes_preview(self):
        report = what_if_trials(
            BASELINE, car=CAR, track="another track", profile=PROFILE
        )
        self.assertFalse(report["what_if_trials"])
        self.assertEqual(report["profile_state"], "profile_car_or_track_mismatch")

    def test_garage_audit_draft_never_authorizes_any_numbers(self):
        from garage_control_catalog import catalog_setup, draft_legal_profile
        audit = catalog_setup(BASELINE, car=CAR, track=TRACK)
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK,
            profile=draft_legal_profile(audit)
        )
        self.assertFalse(report["what_if_trials"])

    def test_stability_what_if_prioritizes_forward_brake_bias_with_evidence(self):
        evidence = [{"setting": "Braking stability", "laps": 3, "votes": 3}]
        source = copy.deepcopy(BASELINE)
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK, goal="stable",
            profile=PROFILE, handling_topics=evidence,
            vehicle_parameters=PARAMETERS,
        )
        self.assertEqual(report["what_if_trials"][0]["topic"], "braking_stability")
        candidate = report["what_if_trials"][0]
        self.assertEqual(candidate["changes"][0]["proposed"], "54.3%")
        self.assertTrue(candidate["has_repeatable_telemetry"])
        self.assertIsNone(candidate["estimated_lap_gain_s"])
        self.assertEqual(BASELINE, source)
        self.assertFalse(report["safe_to_apply_without_live_validation"])

    def test_without_evidence_is_only_goal_heuristic(self):
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK,
            goal="traction", profile=PROFILE,
        )
        self.assertTrue(report["what_if_trials"])
        candidate = report["what_if_trials"][0]
        self.assertEqual(candidate["topic"], "rear_traction")
        self.assertEqual(candidate["changes"][0]["proposed"], "1")
        self.assertFalse(candidate["has_repeatable_telemetry"])
        self.assertIn("no_handling_evidence", candidate["ranking_basis"])

    def test_brake_bias_unknown_direction_blocks_brake_trial(self):
        profile = copy.deepcopy(PROFILE)
        profile["options"][2].pop("bias_direction")
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK, profile=profile, goal="stable"
        )
        self.assertFalse(any(
            t["family"] == "brake_bias" for t in report["what_if_trials"]
        ))

    def test_arb_arm_unknown_mapping_blocks_arb_trial(self):
        profile = copy.deepcopy(PROFILE)
        profile["options"][1].pop("stiffness_direction")
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK, profile=profile, goal="traction"
        )
        self.assertFalse(any(
            t["family"] == "rear_arb" for t in report["what_if_trials"]
        ))

    def test_paired_spring_what_if_modifies_both_not_one_side(self):
        report = what_if_trials(
            BASELINE, car=CAR, track=TRACK,
            profile=PROFILE, vehicle_parameters=PARAMETERS
        )
        pairs = [trial for trial in report["what_if_trials"]
                 if trial["topic"] == "front_spring_rate_what_if"]
        self.assertEqual(len(pairs), 2)
        for pair in pairs:
            self.assertEqual(len(pair["changes"]), 2)
            self.assertFalse(pair["validated_handling_gain"])
            self.assertTrue(pair["sensitivity"]["ride_frequency_after_hz"])

    def test_forbid_readouts_even_if_profile_claims_options(self):
        profile = copy.deepcopy(PROFILE)
        profile["options"].append({
            "path": ["Tires", "LeftFront", "LastHotPressure"],
            "origin": "user_verified_current_open_garage",
            "values": ["22.0 psi", "23.4 psi", "24.0 psi"],
        })
        report = what_if_trials(BASELINE, car=CAR, track=TRACK, profile=profile)
        self.assertEqual(report["verified_options_in_saved_profile"], len(OPTIONS))
        self.assertFalse(any(
            t["changes"][0]["path"][-1] == "LastHotPressure"
            for t in report["what_if_trials"]
        ))

    def test_real_export_can_be_analyzed_without_driving(self):
        doc = parse_export(SYNTHETIC)
        result = run_offline_export(doc)
        self.assertTrue(result["car_supported"])
        self.assertEqual(result["verified_options_in_saved_profile"], 0)
        self.assertEqual(result["what_if_trials"], [])
        self.assertTrue(result["physics"]["spring_corners"])


if __name__ == "__main__":
    unittest.main()
