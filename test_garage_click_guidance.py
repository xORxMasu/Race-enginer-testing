"""Regression tests: real setup instructions must not invent legal click sizes."""
import unittest

from garage_click_guidance import click_plan
from garage_tech import GarageTechMonitor, readable_tech
from gr86_experiment_engine import build_observed_gr86_trials, trial_plan_report
from iracing_setup_export import parse_export
from test_gr86_real_shape import SYNTHETIC_GR86


SPRING = ("Chassis", "LeftFront", "SpringRate")
DAMPER = ("Chassis", "LeftRear", "ReboundStiffness")
BIAS = ("Chassis", "InCarDials", "BrakePressureBias")
HEIGHT = ("Chassis", "LeftFront", "RideHeight")


class ClickInstructionsTests(unittest.TestCase):
    def test_native_damper_one_click_is_expected_not_legal_certification(self):
        for count, expected in ((1, "+8 clicks"), (2, "+9 clicks")):
            with self.subTest(count=count):
                r = click_plan(car="toyotagr86", path=DAMPER,
                               current="+7 clicks", reference="+10 clicks",
                               clicks=count)
                self.assertEqual(r["target"], expected)
                self.assertIn("click", r["instruction"])
                self.assertIn("UP", r["instruction"])
                self.assertEqual(r["status"], "predicted_native_click_counter_unverified")
                self.assertFalse(r["legal_option_verified"])
                self.assertFalse(r["tech_pass_verified_for_target"])

    def test_two_click_request_caps_to_one_when_reference_is_one_count_away(self):
        r = click_plan(car="toyotagr86", path=DAMPER,
                       current="+5 clicks", reference="+4 clicks", clicks=2)
        self.assertEqual(r["clicks"], 1)
        self.assertEqual(r["target"], "+4 clicks")
        self.assertEqual(r["direction"], "DOWN")

    def test_spring_click_does_not_invent_lbs_per_in_step(self):
        r = click_plan(car="toyotagr86", path=SPRING, current="250 lbs/in",
                       reference="300 lbs/in", clicks=2)
        self.assertEqual(r["status"], "one_selection_unknown_value")
        self.assertIsNone(r["target"])
        self.assertIn("+2 garage selections", r["instruction"])
        self.assertIn("300 lbs/in", r["instruction"])

    def test_pressure_converted_equivalence_does_not_create_click(self):
        r = click_plan(car="toyotagr86",
                       path=("Tires", "LeftFront", "StartingPressure"),
                       current="20.0 psi", reference="137.9 kPa")
        self.assertEqual(r["status"], "no_change")

    def test_fixed_and_noneditable_fields_never_get_clicked(self):
        for path, cur, ref in (
            (BIAS, "50.0%", "51.0%"),
            (HEIGHT, "4.5 in", "4.3 in"),
            (("Chassis", "Front", "QuantumAdjustment"), "1", "2"),
        ):
            self.assertEqual(click_plan(car="toyotagr86", path=path,
                             current=cur, reference=ref)["status"], "blocked")

    def test_verified_session_list_yields_actual_next_value(self):
        options = ["200 lbs/in", "250 lbs/in", "300 lbs/in"]
        r = click_plan(car="toyotagr86", path=SPRING,
                       current="200 lbs/in", reference="300 lbs/in",
                       clicks=1, verified_options=options,
                       verified_origin="current_session_live_garage_options")
        self.assertEqual(r["target"], "250 lbs/in")
        self.assertEqual(r["status"], "verified_current_session_option")
        self.assertTrue(r["legal_option_verified"])
        self.assertFalse(r["tech_pass_verified_for_target"])
        second = click_plan(car="toyotagr86", path=SPRING,
                            current="200 lbs/in", reference="300 lbs/in",
                            clicks=2, verified_options=options,
                            verified_origin="current_session_live_garage_options")
        self.assertEqual(second["target"], "300 lbs/in")
        self.assertEqual(second["clicks"], 2)

    def test_historic_choices_do_not_gain_live_verification(self):
        r = click_plan(car="toyotagr86", path=SPRING, current="250 lbs/in",
                       reference="300 lbs/in",
                       verified_options=["250 lbs/in", "300 lbs/in"],
                       verified_origin="offline_htm_snapshot")
        self.assertEqual(r["status"], "one_selection_unknown_value")
        self.assertFalse(r["legal_option_verified"])

    def test_fixed_and_failed_tech_prohibit_progress_trials(self):
        for tech, fixed in (("failed", False), ("passed", True)):
            r = click_plan(car="toyotagr86", path=DAMPER,
                           current="+7 clicks", reference="+10 clicks",
                           tech_status=tech, fixed_session=fixed)
            self.assertEqual(r["status"], "blocked")

    def test_gr86_real_shape_generates_clicks_for_numeric_damper(self):
        base = parse_export(SYNTHETIC_GR86)
        # Add a rear rebound value to the shared synthetic structure.
        base["setup"]["Chassis"]["LeftRear"]["ReboundStiffness"] = "+10 clicks"
        altered = parse_export(SYNTHETIC_GR86)
        altered["setup"]["Chassis"]["LeftRear"]["ReboundStiffness"] = "+7 clicks"
        result = build_observed_gr86_trials(base, altered)
        damper = next(t for t in result["trials"]
                      if t["system"] == "Damper rebound")
        row = damper["changes"][0]
        self.assertEqual(row["one_click"]["target"], "+8 clicks")
        self.assertEqual(row["two_click"]["target"], "+9 clicks")
        self.assertIn("NEXT TEST", trial_plan_report(result))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.monitor = GarageTechMonitor()
        self.kw = dict(car="toyotagr86", track="oulton islandhistoric",
                       session=3, version="2026", ruleset="open")
        self.driver_pass = {"DriverSetupPassedTech": True,
                            "DriverSetupName": "my_setup", "DriverSetupLoadTypeName": "user"}
        self.driver_fail = dict(self.driver_pass, DriverSetupPassedTech=False)

    @staticmethod
    def setup(rate="300 lbs/in", other=None):
        return {"Chassis": {
            "LeftFront": {"SpringRate": rate, "RideHeight": "4.5 in"},
            "RightFront": {"SpringRate": other or rate},
            "InCarDials": {"BrakePressureBias": "50.0%"},
        }}

    def test_failed_tech_single_changed_control_offers_known_pass_reversion(self):
        before = self.setup()
        after = self.setup()
        after["Chassis"]["LeftFront"]["SpringRate"] = "250 lbs/in"
        self.monitor.observe(driver_info=self.driver_pass, setup=before, **self.kw)
        failure = self.monitor.observe(driver_info=self.driver_fail, setup=after, **self.kw)
        self.assertEqual(failure["status"], "failed")
        self.assertEqual(len(failure["rollback_group"]), 1)
        self.assertEqual(failure["rollback_group"][0]["previous_passing"], "300 lbs/in")
        self.assertFalse(failure["specific_illegal_setting_known"])
        self.assertIn("300 lbs/in", readable_tech(failure))

    def test_two_symmetric_springs_can_revert_as_one_group(self):
        self.monitor.observe(driver_info=self.driver_pass,
                             setup=self.setup(), **self.kw)
        failure = self.monitor.observe(driver_info=self.driver_fail,
                                      setup=self.setup("250 lbs/in"), **self.kw)
        self.assertEqual(len(failure["rollback_group"]), 2)

    def test_many_changes_never_diagnose_individual_failure(self):
        self.monitor.observe(driver_info=self.driver_pass,
                             setup=self.setup(), **self.kw)
        after = self.setup("250 lbs/in")
        after["Chassis"]["Front"] = {"ToeIn": '-6/64"'}
        fail = self.monitor.observe(driver_info=self.driver_fail,
                                    setup=after, **self.kw)
        self.assertEqual(fail["rollback_group"], [])
        self.assertIn("Several controls", readable_tech(fail))

    def test_missing_tech_signal_cannot_create_recovery(self):
        self.monitor.observe(driver_info={}, setup=self.setup(), **self.kw)
        fail = self.monitor.observe(driver_info=self.driver_fail,
                                   setup=self.setup("250 lbs/in"), **self.kw)
        self.assertEqual(fail["rollback_group"], [])


if __name__ == "__main__":
    unittest.main()
