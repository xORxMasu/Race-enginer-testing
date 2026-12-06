"""Regression for the bug: live GR86 ignored previously compared .htm setups."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest

from garage_reference_store import (
    load_reference_pair, save_reference_pair, observed_live_trials,
)
from test_gr86_real_shape import SYNTHETIC_GR86
from iracing_setup_export import parse_export


def setup_pair():
    baseline = parse_export(SYNTHETIC_GR86)
    modified = deepcopy(baseline)
    modified["setup_name"] = "modified"
    modified["setup"]["Chassis"]["LeftFront"]["ReboundStiffness"] = "+7 clicks"
    modified["setup"]["Chassis"]["LeftFront"]["SpringRate"] = "250 lbs/in"
    modified["setup"]["Chassis"]["RightFront"]["SpringRate"] = "250 lbs/in"
    modified["setup"]["Chassis"]["LeftFront"]["RideHeight"] = "4.2 in"
    return baseline, modified


class SavedReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "saved.json"
        self.base, self.modified = setup_pair()

    def test_compare_persists_across_restart_and_no_private_notes(self):
        pair = save_reference_pair(self.path, self.base, self.modified)
        saved = load_reference_pair(self.path)
        self.assertEqual(saved["car_id"], "toyota_gr86")
        self.assertEqual(saved["modified_name"], "modified")
        self.assertFalse(saved["legal_steps_verified"])
        self.assertEqual(pair, saved)
        data = json.loads(self.path.read_text("utf-8"))
        fields = json.dumps(data).lower()
        self.assertNotIn("historical notes", fields)
        self.assertNotIn("rideheight", fields)
        self.assertNotIn("brakepressurebias", fields)
        self.assertIn("reboundstiffness", fields)

    def test_live_gr86_from_saved_pair_has_specific_damper_test(self):
        save_reference_pair(self.path, self.base, self.modified)
        saved = load_reference_pair(self.path)   # simulator app restart
        trials = observed_live_trials(
            saved, car="toyotagr86", current_setup=self.modified["setup"],
            track="oultonpark islandhistoric", tech_status="passed",
        )
        self.assertGreaterEqual(len(trials), 2)
        chosen = trials[0]
        self.assertEqual(chosen["path"][-1], "ReboundStiffness")
        self.assertEqual(chosen["current"], "+7 clicks")
        self.assertEqual(chosen["alternative"], "+22 clicks")
        self.assertEqual(chosen["instruction"]["target"], "+8 clicks")
        self.assertIn("UP", chosen["instruction"]["instruction"])
        self.assertFalse(chosen["instruction"]["legal_option_verified"])

    def test_live_spring_trial_has_direction_not_fabricated_step(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        trials = observed_live_trials(
            saved, car="toyotagr86", current_setup=self.modified["setup"],
            tech_status="unknown",
        )
        spring = next(x for x in trials
                      if x["path"] == ["Chassis", "LeftFront", "SpringRate"])
        self.assertEqual(spring["instruction"]["status"], "one_selection_unknown_value")
        self.assertIsNone(spring["instruction"]["target"])
        self.assertIn("300 lbs/in", spring["instruction"]["instruction"])
        self.assertEqual(spring["paired_path"],
                         ["Chassis", "RightFront", "SpringRate"])

    def test_reference_reverse_direction_when_live_matches_baseline(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        trials = observed_live_trials(
            saved, car="toyotagr86", current_setup=self.base["setup"],
            tech_status="passed",
        )
        damper = next(x for x in trials if x["path"][-1] == "ReboundStiffness")
        self.assertEqual(damper["instruction"]["target"], "+21 clicks")
        self.assertEqual(damper["instruction"]["direction"], "DOWN")

    def test_no_stale_suggestion_if_neither_reading_matches(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        different = deepcopy(self.modified["setup"])
        different["Chassis"]["LeftFront"]["ReboundStiffness"] = "+35 clicks"
        different["Chassis"]["LeftFront"]["SpringRate"] = "410 lbs/in"
        different["Chassis"]["RightFront"]["SpringRate"] = "410 lbs/in"
        trials = observed_live_trials(saved, car="toyotagr86",
                                      current_setup=different, tech_status="passed")
        self.assertFalse(any(x["family"] in ("Spring rate", "Damper rebound")
                             for x in trials))

    def test_fixed_session_and_failed_tech_never_suggest_changes(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        self.assertEqual(observed_live_trials(
            saved, car="toyotagr86", current_setup=self.modified["setup"],
            tech_status="failed"), [])
        self.assertEqual(observed_live_trials(
            saved, car="toyotagr86", current_setup=self.modified["setup"],
            fixed_session=True), [])

    def test_wrong_car_and_malformed_or_missing_reference_ignored(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        self.assertEqual(observed_live_trials(
            saved, car="v8supercars holden2014",
            current_setup=self.modified["setup"]), [])
        self.path.write_text("{garbled", encoding="utf-8")
        self.assertIsNone(load_reference_pair(self.path))

    def test_cold_pressure_alias_maps_to_starting_pressure(self):
        saved = save_reference_pair(self.path, self.base, self.modified)
        updated = deepcopy(self.modified["setup"])
        updated["Tires"]["LeftFront"]["StartingPressure"] = "24.5 psi"
        self.base["setup"]["Tires"]["LeftFront"]["StartingPressure"] = "25.0 psi"
        self.modified["setup"]["Tires"]["LeftFront"]["StartingPressure"] = "24.5 psi"
        saved = save_reference_pair(self.path, self.base, self.modified)
        live = deepcopy(updated)
        live["Tires"]["LeftFront"]["ColdPressure"] = live["Tires"]["LeftFront"].pop("StartingPressure")
        trials = observed_live_trials(saved, car="toyotagr86", current_setup=live)
        pressure = next(x for x in trials if x["path"][-1] == "ColdPressure")
        self.assertEqual(pressure["instruction"]["status"], "one_selection_unknown_value")
        self.assertIn("25.0 psi", pressure["instruction"]["instruction"])


if __name__ == "__main__":
    unittest.main()
