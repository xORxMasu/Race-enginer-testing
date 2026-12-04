"""Model tests for actual-live-garage attestation; all fixtures are SYNTHETIC.

No fake garage choices are installed as real Holden legal choices.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from garage_calibration import (
    LiveGarageCalibration, control_choices, load_runtime_profile,
    merge_capture, numeric, save_profile, physically_equal, compatible_units,
)
from advanced_setup_diagnosis import verified_numeric_trial_previews

CAR = "v8supercars holden2014"
TRACK = "roadatlanta full"
BASE = {
    "Chassis": {
        "Front": {"BrakePressureBias": "53.9%", "ARBArmSetting": "1"},
        "Rear": {"ARBArmSetting": "2"},
        "LeftFront": {"Camber": "-4.5 deg", "CornerWeight": "852 lbs"},
        "RightFront": {"Camber": "-4.5 deg", "CornerWeight": "855 lbs"},
        "LeftRear": {"ToeIn": "+0.039 \""},
    },
    "Tires": {"LeftFront": {"LastHotPressure": "24.0 psi"}},
}
PATH = ("Chassis", "Front", "BrakePressureBias")
def snapshot(setup=BASE, *, car=CAR, track=TRACK, num=9, garage=True, connected=True):
    return {
        "connected": connected, "car": car, "track": track,
        "session_num": num, "in_garage": garage,
        "setup": deepcopy(setup),
    }
def adjusted(path, value, extra=None):
    d = deepcopy(BASE)
    entry = d
    for key in path[:-1]:
        entry = entry[key]
    entry[path[-1]] = value
    if extra is not None:
        entry = d
        for key in extra[0][:-1]:
            entry = entry[key]
        entry[extra[0][-1]] = extra[1]
    return d

class GarageCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.cal = LiveGarageCalibration(runtime_id="TEST_APPLICATION_PROCESS")

    def test_only_potential_controls_not_readouts(self):
        choices = control_choices(BASE, car=CAR, track=TRACK)
        paths = {x["path"] for x in choices}
        self.assertIn(PATH, paths)
        self.assertIn(("Chassis", "LeftFront", "Camber"), paths)
        self.assertNotIn(("Chassis", "LeftFront", "CornerWeight"), paths)
        self.assertNotIn(("Tires", "LeftFront", "LastHotPressure"), paths)

    def test_requires_live_garage_and_session(self):
        for args in (
            {"garage": False},
            {"connected": False},
            {"num": None},
            {"car": "Ferrari GT3"},
            {"track": ""},
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    self.cal.start(snapshot(**args), PATH)

    def test_requires_actual_one_click_attestation(self):
        self.cal.start(snapshot(), PATH)
        with self.assertRaises(ValueError):
            self.cal.observe_one_click(snapshot(adjusted(PATH, "54.3%")))
        with self.assertRaises(ValueError):
            self.cal.observe_one_click(snapshot(), user_attests_one_click=True)

    def test_rejects_unit_or_non_numeric_change(self):
        self.cal.start(snapshot(), PATH)
        for value in ("52", "unknown", "55 psi"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.cal.observe_one_click(
                        snapshot(adjusted(PATH,value)),
                        user_attests_one_click=True,
                    )

    def test_psi_kpa_equivalence_not_mistaken_for_a_garage_click(self):
        self.assertTrue(physically_equal("20.0 psi", "137.9 kPa"))
        self.assertTrue(physically_equal("137.9 kPa", "20.0 psi"))
        self.assertFalse(physically_equal("20.0 psi", "144.8 kPa"))
        self.assertTrue(compatible_units("20.0 psi", "144.8 kPa"))
        self.assertFalse(compatible_units("20.0 psi", "20.0 %"))
        self.assertFalse(physically_equal("53.9%", "53.9 kPa"))

    def test_pressure_click_detected_across_psi_kpa_sdk_display(self):
        path=("Tires","LeftFront","ColdPressure")
        before=deepcopy(BASE)
        before["Tires"]["LeftFront"]["ColdPressure"]="20.0 psi"
        cal=LiveGarageCalibration(runtime_id="TEST_PRESSURE")
        cal.start(snapshot(before),path)
        # SDK changes displayed units from psi to kPa; an actual one-click
        # increase is physically larger, not just an equivalent pressure.
        changed=deepcopy(before)
        changed["Tires"]["LeftFront"]["ColdPressure"]="144.8 kPa"
        result=cal.observe_one_click(
            snapshot(changed),user_attests_one_click=True
        )
        self.assertEqual(result["observed_one_click"],"144.8 kPa")
        # The original may reappear in different units after Apply.
        restored=deepcopy(before)
        restored["Tires"]["LeftFront"]["ColdPressure"]="137.9 kPa"
        cal.confirm_restored(snapshot(restored))
        saved=cal.complete(user_attests_restored=True,
                           physical_direction="numeric_increase_pressure")
        self.assertTrue(saved["entry"]["mixed_units_at_capture"])
        self.assertEqual(
            set(saved["entry"]["values"]), {"20.0 psi","144.8 kPa"}
        )
        self.assertFalse(saved["entry"]["complete_legal_range_known"])

    def test_pressure_unit_switch_without_actual_click_is_rejected(self):
        path=("Tires","LeftFront","ColdPressure")
        setup=deepcopy(BASE)
        setup["Tires"]["LeftFront"]["ColdPressure"]="20.0 psi"
        self.cal.start(snapshot(setup),path)
        changed=deepcopy(setup)
        changed["Tires"]["LeftFront"]["ColdPressure"]="137.9 kPa"
        with self.assertRaisesRegex(ValueError,"no physical change"):
            self.cal.observe_one_click(
                snapshot(changed),user_attests_one_click=True
            )

    def test_sdk_unchanged_reports_apply_and_exact_old_new(self):
        self.cal.start(snapshot(), PATH)
        with self.assertRaisesRegex(ValueError,"press Apply"):
            self.cal.observe_one_click(
                snapshot(),user_attests_one_click=True
            )

    def test_unit_switch_on_other_pressure_field_not_second_click(self):
        path=("Tires","LeftFront","ColdPressure")
        setup=deepcopy(BASE)
        setup["Tires"]["LeftFront"]["ColdPressure"]="20.0 psi"
        setup["Tires"]["RightFront"]={"ColdPressure":"21.0 psi"}
        changed=deepcopy(setup)
        changed["Tires"]["LeftFront"]["ColdPressure"]="144.8 kPa"
        changed["Tires"]["RightFront"]["ColdPressure"]="144.8 kPa"
        self.cal.start(snapshot(setup),path)
        self.cal.observe_one_click(
            snapshot(changed),user_attests_one_click=True
        )
        # Front right is physically unchanged; no second click is inferred.

    def test_restore_requires_original_physical_pressure(self):
        path=("Tires","LeftFront","ColdPressure")
        before=deepcopy(BASE)
        before["Tires"]["LeftFront"]["ColdPressure"]="20.0 psi"
        self.cal.start(snapshot(before),path)
        changed=deepcopy(before)
        changed["Tires"]["LeftFront"]["ColdPressure"]="144.8 kPa"
        self.cal.observe_one_click(
            snapshot(changed),user_attests_one_click=True
        )
        with self.assertRaisesRegex(ValueError,"not restored"):
            self.cal.confirm_restored(snapshot(changed))

    def test_rejects_second_independent_control_change(self):
        self.cal.start(snapshot(), PATH)
        with self.assertRaisesRegex(ValueError, "Other garage"):
            self.cal.observe_one_click(
                snapshot(adjusted(
                    PATH, "54.3%",
                    extra=(("Chassis","Rear","ARBArmSetting"),"3")
                )),
                user_attests_one_click=True,
            )

    def test_allows_side_effect_readout_change(self):
        self.cal.start(snapshot(), PATH)
        report = self.cal.observe_one_click(
            snapshot(adjusted(
                PATH, "54.3%",
                extra=(("Chassis","LeftFront","CornerWeight"),"850 lbs")
            )),
            user_attests_one_click=True,
        )
        self.assertEqual(report["observed_one_click"], "54.3%")

    def test_rejects_changed_session_car_or_track_mid_capture(self):
        self.cal.start(snapshot(), PATH)
        for wrong in (
            {"num": 10},
            {"track": "another track"},
            {"car": "v8supercars ford2014"},
            {"garage": False},
        ):
            with self.subTest(wrong=wrong):
                with self.assertRaises(ValueError):
                    self.cal.observe_one_click(
                        snapshot(adjusted(PATH,"54.3%"), **wrong),
                        user_attests_one_click=True,
                    )

    def test_requires_restore_before_saving(self):
        self.cal.start(snapshot(), PATH)
        self.cal.observe_one_click(snapshot(adjusted(PATH, "54.3%")),
                                   user_attests_one_click=True)
        with self.assertRaises(ValueError):
            self.cal.confirm_restored(snapshot(adjusted(PATH, "54.3%")))
        with self.assertRaises(ValueError):
            self.cal.complete(user_attests_restored=True)
        self.cal.confirm_restored(snapshot())
        with self.assertRaises(ValueError):
            self.cal.complete(user_attests_restored=False)

    def _finish(self, path=PATH, changed="54.3%", mapping="numeric_increase_front"):
        self.cal.start(snapshot(), path)
        self.cal.observe_one_click(
            snapshot(adjusted(path,changed)), user_attests_one_click=True
        )
        self.cal.confirm_restored(snapshot())
        return self.cal.complete(
            physical_direction=mapping, user_attests_restored=True
        )

    def test_exact_two_real_options_and_explicit_mapping(self):
        result = self._finish()
        entry = result["entry"]
        self.assertEqual(entry["values"], ["53.9%", "54.3%"])
        self.assertEqual(entry["bias_direction"], "numeric_increase_front")
        self.assertFalse(entry["complete_legal_range_known"])
        self.assertTrue(entry["original_restored"])
        self.assertEqual(entry["origin"], "user_verified_current_open_garage")

    def test_unknown_mapping_saved_but_no_directional_numeric_trial(self):
        result = self._finish(mapping=None)
        self.assertNotIn("bias_direction",result["entry"])
        profile=merge_capture({},result)
        issue={"code":"rear_wheel_slowdown_under_braking","corroborated":True,
               "evidence_source":"SYNTHETIC DRIVER CONFIRMATION"}
        out=verified_numeric_trial_previews(
            BASE, car=CAR, track=TRACK, profile=profile, issues=[issue],
            current_session_num=9, in_garage=True
        )
        self.assertFalse(out["numeric_trials"])

    def test_live_verified_bias_appears_as_conditional_exact_trial(self):
        result=self._finish()
        profile=merge_capture({},result)
        issues=[{"code":"rear_wheel_slowdown_under_braking",
                 "corroborated":True,"evidence_source":"SYNTHETIC DRIVER"}]
        out=verified_numeric_trial_previews(
            BASE, car=CAR, track=TRACK, profile=profile,
            issues=issues,current_session_num=9,in_garage=True
        )
        self.assertEqual(out["numeric_trials"][0]["garage_changes"][0]["test"],"54.3%")
        self.assertTrue(out["numeric_trials"][0]["has_current_session_user_attestation"])
        self.assertFalse(out["safe_to_apply_without_rechecking_iracing"])

    def test_no_false_numeric_trial_from_uncorroborated_issue(self):
        result=self._finish()
        profile=merge_capture({},result)
        out=verified_numeric_trial_previews(
            BASE,car=CAR,track=TRACK,profile=profile,
            current_session_num=9,in_garage=True,
            issues=[{"code":"rear_wheel_slowdown_under_braking",
                     "corroborated":False,"evidence_source":"none"}]
        )
        self.assertFalse(out["numeric_trials"])

    def test_wrong_direction_mapping_not_accepted(self):
        self.cal.start(snapshot(),PATH)
        self.cal.observe_one_click(snapshot(adjusted(PATH,"54.3%")),
                                   user_attests_one_click=True)
        self.cal.confirm_restored(snapshot())
        with self.assertRaises(ValueError):
            self.cal.complete(physical_direction="numeric_increase_stiffens",
                              user_attests_restored=True)

    def test_mapped_camber_exact_two_values_but_no_invented_range(self):
        path=("Chassis","LeftFront","Camber")
        result=self._finish(path, "-4.6 deg", mapping=None)
        self.assertEqual(result["entry"]["values"],["-4.6 deg","-4.5 deg"])
        self.assertNotIn("caster_direction",result["entry"])

    def test_merge_preserves_matching_controls_and_replaces_same_path(self):
        first=self._finish()
        p=merge_capture({},first)
        second=self._finish(("Chassis","Rear","ARBArmSetting"),"3",
                            mapping="numeric_increase_stiffens")
        p=merge_capture(p,second)
        self.assertEqual(len(p["options"]),2)
        self.assertTrue(p["verified_current_session"])
        self.assertEqual(p["session_num"],9)
        again=self._finish()
        p=merge_capture(p,again)
        self.assertEqual(len(p["options"]),2)

    def test_stale_runtime_or_track_profile_is_rejected(self):
        result=self._finish()
        profile=merge_capture({},result)
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/"calibration.json"
            save_profile(file,profile)
            self.assertEqual(
                len(load_runtime_profile(
                    file,runtime_id=self.cal.runtime_id,snapshot=snapshot()
                )["options"]),1
            )
            for runtime,kwargs in (
                ("NEW_PROCESS",{}),
                (self.cal.runtime_id,{"num":10}),
                (self.cal.runtime_id,{"track":"another track"}),
            ):
                with self.subTest(runtime=runtime,kwargs=kwargs):
                    self.assertEqual(
                        load_runtime_profile(
                            file,runtime_id=runtime,snapshot=snapshot(**kwargs)
                        ),{}
                    )

    def test_other_session_replaces_old_profile(self):
        first=self._finish()
        old=merge_capture({},first)
        new=deepcopy(first)
        new["identity"]=("holden_vf_2014","roadatlantafull",19)
        newer=merge_capture(old,new)
        self.assertEqual(len(newer["options"]),1)
        self.assertEqual(newer["session_num"],19)

    def test_rejects_readouts(self):
        with self.assertRaises(ValueError):
            self.cal.start(snapshot(),("Chassis","LeftFront","CornerWeight"))

    def test_supported_signed_numeric_parsing(self):
        self.assertEqual(numeric("-4.5 deg"),(-4.5,"deg"))
        self.assertEqual(numeric("+0.039 \""),(.039,'"'))
        self.assertIsNone(numeric("NaN deg"))
        self.assertIsNone(numeric("unavailable"))


if __name__ == "__main__":
    unittest.main()
