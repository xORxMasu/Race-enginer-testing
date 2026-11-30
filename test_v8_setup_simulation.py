"""Synthetic setup-coaching scenarios exercising the real engine safeguards.

Do not interpret scenario results as iRacing physics or predicted lap times.
"""
import unittest
from copy import deepcopy

from v8_setup_simulation import SCENARIOS, run_suite, simulate, observed, Scenario
from v8_garage_profiles import validated_options

# Anonymized test fixture structurally matching a Holden garage HTML export.
# Values are illustrative: this does not certify legal adjustment increments.
SETUP = {
    "Chassis": {
        "Front": {"BrakePressureBias": "53.9%", "ARBArmSetting": "1"},
        "LeftFront": {"SpringRate": "743 lbs/in",
                      "LSCompDamping": "5 clicks", "RideHeight": "4.43 in"},
        "RightFront": {"SpringRate": "743 lbs/in", "HSRbdDamping": "7 clicks"},
        "Rear": {"ARBArmSetting": "2", "WingSetting": "22.5 deg"},
        "LeftRear": {"SpringRate": "629 lbs/in", "LSRbdDamping": "12 clicks"},
        "RightRear": {"SpringRate": "629 lbs/in", "RideHeight": "5.25 in"},
    },
    "Tires": {"LeftFront": {"ColdPressure": "20.5 psi", "LastHotPressure": "23.4 psi"}},
}
CAR = "v8supercars holden2014"


class SimulatedSetupTests(unittest.TestCase):
    def test_all_defined_scenarios_produce_expected_topics(self):
        initial = deepcopy(SETUP)
        results = run_suite(SETUP, car=CAR)
        self.assertEqual(len(results), len(SCENARIOS))
        for scenario, report in zip(SCENARIOS, results):
            with self.subTest(scenario=scenario.name):
                self.assertEqual(report["topics"], scenario.expected)
                self.assertTrue(report["input_setup_unchanged"])
                self.assertEqual(report["numeric_targets"], ())
        self.assertEqual(SETUP, initial)

    def test_rear_traction_is_not_arb_only(self):
        result = simulate(SCENARIOS[1], SETUP)
        self.assertTrue(result["inspect_paths"])
        self.assertTrue(any("SpringRate" in p for p in result["inspect_paths"]))
        self.assertFalse(all("ARB" in p[-1] for p in result["inspect_paths"]))

    def test_braking_refers_to_exported_brake_pressure_bias(self):
        result = simulate(SCENARIOS[2], SETUP)
        self.assertIn(("Chassis", "Front", "BrakePressureBias"), result["inspect_paths"])
        self.assertEqual(result["numeric_targets"], ())

    def test_three_independent_areas_not_same_field(self):
        result = simulate(SCENARIOS[3], SETUP)
        self.assertEqual(len(result["topics"]), 3)
        self.assertEqual(len(result["inspect_paths"]), 3)
        self.assertEqual(len(set(result["inspect_paths"])), 3)

    def test_locked_setup_allows_no_adjustment(self):
        result = simulate(SCENARIOS[3], SETUP, open_setup=False)
        self.assertEqual(len(result["topics"]), 3)
        self.assertEqual(result["inspect_paths"], ())
        self.assertEqual(result["numeric_targets"], ())
        self.assertEqual(result["result"], "locked_session_diagnostics_only")

    def test_unsupported_car_gets_no_numeric_or_investigation(self):
        result = simulate(SCENARIOS[3], SETUP, car="GT3 Porsche")
        self.assertEqual(result["topics"], ())
        self.assertEqual(result["inspect_paths"], ())

    def test_read_only_measurement_never_becomes_target(self):
        candidate = simulate(Scenario(
            "Measurement only", (observed("Front grip"),),
            ("front grip",), "Readout must not be adjustable"),
            {"Chassis": {"LeftFront": {"RideHeight": "4.43 in"}}})
        self.assertEqual(candidate["inspect_paths"], ())

    def test_fabricated_legal_values_rejected(self):
        options = [{"path": ["Chassis", "LeftFront", "SpringRate"],
                    "values": ["700 lbs/in", "743 lbs/in", "800 lbs/in"],
                    "origin": "synthetic_simulation"}]
        self.assertEqual(
            validated_options(CAR, SETUP, options, open_setup=True), ())

    def test_real_iformat_export_can_drive_same_simulation(self):
        from test_iracing_setup_export import SYNTHETIC
        from iracing_setup_export import parse_export
        parsed = parse_export(SYNTHETIC)
        result = run_suite(parsed["setup"], car=parsed["car"])
        self.assertEqual(result[0]["topics"], ("front grip",))
        self.assertEqual(result[0]["numeric_targets"], ())
        self.assertFalse(parsed["legal_values_verified"])

    def test_invalid_votes_and_insufficient_laps_suppress_advice(self):
        report = simulate(Scenario(
            "Weak", (observed("Front grip", laps=2, votes=2),),
            (), "Not enough evidence"), SETUP)
        self.assertEqual(report["topics"], ())
        self.assertEqual(report["inspect_paths"], ())


if __name__ == "__main__":
    unittest.main()
