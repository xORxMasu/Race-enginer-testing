"""Regression coverage for passive calibration and safe GR86 SQLite evidence."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from garage_autolearn import PassiveGarageIntelligence, assess_setting
from sqlite_telemetry_analysis import analyze_local_sqlite, readable_sqlite_report


def gr86_setup(*, arb="3", pressure="20.0 psi", hot="22.0 psi"):
    return {"Chassis": {
        "Front": {"BrakePressureBias": "50.0%",
                  "LeftFront": {"ColdPressure": pressure,
                                "LastHotPressure": hot,
                                "Camber": "-3.0 deg"}},
        "Rear": {"ARBArmSetting": arb},
    }}


class PassiveGarageLearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "observed.json"
        self.clock = lambda: 1000.0
        self.ai = PassiveGarageIntelligence(self.path, clock=self.clock)
        self.keys = dict(car="toyotagr86", track="Oulton Park",
                         session=4, build="2026.12", ruleset="open")

    def observe(self, setup, **kwargs):
        return self.ai.observe(setup=setup, in_garage=True,
                               **dict(self.keys, **kwargs))

    def test_baseline_and_changes_learn_without_wizard(self):
        initial = self.observe(gr86_setup())
        self.assertTrue(initial["no_wizard_required"])
        self.assertEqual(initial["changes"], [])
        changed = self.observe(gr86_setup(arb="4", hot="25.0 psi"))
        self.assertEqual(len(changed["changes"]), 1)
        self.assertEqual(changed["changes"][0]["after"], "4")
        report = self.ai.summary()
        self.assertGreaterEqual(report["controls_seen"], 2)
        self.assertEqual(report["controls_with_multiple_values"], 1)
        self.assertEqual(report["verified_legal_limits"], 0)
        self.assertEqual(report["tech_status"], "not_exposed_by_public_sdk")
        stored = json.loads(self.path.read_text("utf-8"))
        event = next(iter(stored["contexts"].values()))["events"][0]
        self.assertFalse(event["adjacent_click_verified"])
        self.assertFalse(event["tech_verified"])
        self.assertFalse(event["coupled_or_multi_control"])
        restarted = PassiveGarageIntelligence(self.path)
        self.assertEqual(len(restarted.data["contexts"]), 1)

    def test_multiple_change_snapshot_is_not_one_click(self):
        self.observe(gr86_setup())
        changed = self.observe(gr86_setup(arb="4", pressure="21.0 psi"))
        self.assertEqual(len(changed["changes"]), 2)
        report = next(iter(self.ai.data["contexts"].values()))["events"][-1]
        self.assertTrue(report["coupled_or_multi_control"])
        self.assertFalse(report["adjacent_click_verified"])

    def test_converted_pressure_does_not_create_fictitious_click(self):
        self.observe(gr86_setup(pressure="20.0 psi"))
        result = self.observe(gr86_setup(pressure="137.9 kPa"))
        self.assertEqual(result["changes"], [])
        self.assertEqual(self.ai.summary()["controls_with_multiple_values"], 0)

    def test_new_session_and_build_never_count_as_edits(self):
        self.observe(gr86_setup(arb="3"))
        self.assertEqual(self.observe(gr86_setup(arb="5"), session=5)["changes"], [])
        self.assertEqual(self.observe(gr86_setup(arb="6"), session=5, build="2027.01")["changes"], [])
        self.assertEqual(len(self.ai.data["contexts"]), 2)

    def test_do_not_learn_while_on_track(self):
        self.observe(gr86_setup())
        response = self.ai.observe(setup=gr86_setup(arb="5"),
                                   in_garage=False, **self.keys)
        self.assertEqual(response["status"], "waiting_for_visible_garage")
        self.assertEqual(self.observe(gr86_setup(arb="6"))["changes"], [])

    def test_observed_is_not_verified_or_hard_limit(self):
        self.observe(gr86_setup(arb="3"))
        self.observe(gr86_setup(arb="4"))
        check = self.ai.inspect("toyotagr86",
                                ("Chassis", "Rear", "ARBArmSetting"), "4", "3")
        self.assertEqual(check["status"], "observed_needs_validation")
        self.assertFalse(check["observed_min_is_legal_min"])
        self.assertFalse(check["observed_max_is_legal_max"])
        unknown = self.ai.inspect("toyotagr86",
                                  ("Chassis", "Rear", "ARBArmSetting"), "4", "999")
        self.assertEqual(unknown["status"], "unknown")
        self.assertEqual(self.ai.previous_observed_value("toyotagr86",
            ("Chassis", "Rear", "ARBArmSetting"), "4"), "3")

    def test_fixed_brake_bias_and_readouts_cannot_be_adjusted(self):
        fixed = assess_setting("toyotagr86", ("Chassis", "Front", "BrakePressureBias"),
                               "50%", "52%", observed_values=("52%",))
        self.assertEqual(fixed["status"], "blocked")
        readout = assess_setting("toyotagr86", ("Chassis", "Front", "LeftFront",
            "LastHotPressure"), "22.0 psi", "23.0 psi")
        self.assertEqual(readout["status"], "blocked")

    def test_explicit_verified_min_max_and_tech(self):
        path = ("Chassis", "Rear", "ARBArmSetting")
        self.assertEqual(assess_setting("toyotagr86", path, "4", "6",
                         verified_max=5)["status"], "blocked")
        self.assertEqual(assess_setting("toyotagr86", path, "4", "3",
                         verified_tech_result="failed")["status"], "blocked")
        self.assertEqual(assess_setting("toyotagr86", path, "4", "3",
                         verified_choices=["3", "4"], verified_tech_result="passed")["status"], "verified")
        self.assertEqual(assess_setting("toyotagr86", path, "4", "5",
                         verified_choices=["3", "4"])["status"], "blocked")


class SQLiteTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "samples.sqlite3"
        self.db = sqlite3.connect(self.path)
        self.db.execute("CREATE TABLE samples (session TEXT, captured REAL, payload TEXT)")
        self.db.execute("CREATE TABLE laps (captured REAL, car TEXT, track TEXT, payload TEXT)")
        self.addCleanup(self.db.close)

    def test_real_shape_sqlite_review_is_read_only_and_no_setup_claims(self):
        for i in range(130):
            telem = {"IsOnTrack": True, "OnPitRoad": False,
                     "Lap": 7, "LapDistPct": i / 130, "Speed": 23.0,
                     "Brake": 0.45 if i < 45 else 0.0,
                     "Throttle": 0.7 if i > 65 else 0.1,
                     "LatAccel": 9.2, "YawRate": 0.21,
                     "SteeringWheelAngle": 0.2,
                     "LFshockVel": 0.13, "RFshockVel": -.17,
                     "LRshockVel": 0.12, "RRshockVel": -.14,
                     "LFspeed": None, "RFspeed": None, "LRspeed": None, "RRspeed": None}
            self.db.execute("INSERT INTO samples VALUES (?,?,?)",
                ("session-a", i, json.dumps({
                    "car": "Toyota GR86", "track": "Oulton Park Circuit",
                    "telemetry": telem})))
        self.db.execute("INSERT INTO samples VALUES (?,?,?)",
             ("other", 999, json.dumps({"car":"Holden Commodore 2014","track":"Road Atlanta","telemetry":{}})))
        self.db.execute("INSERT INTO laps VALUES (?,?,?,?)",
            (100, "Toyota GR86", "Oulton Park Circuit", json.dumps({"lap":7,"time":112})))
        self.db.commit()
        self.db.close()
        report = analyze_local_sqlite(self.path)
        self.assertEqual(report["matched_samples"], 130)
        self.assertEqual(report["usable_on_track_samples"], 130)
        self.assertEqual(report["lap_records"], 1)
        self.assertFalse(report["wheel_speeds_available"])
        self.assertFalse(report["ride_heights_available"])
        self.assertTrue(report["sector_observations"])
        self.assertIn("not linked to a particular .sto", readable_sqlite_report(report))

    def test_missing_schema_rejected(self):
        self.db.execute("DROP TABLE laps")
        self.db.commit()
        self.db.close()
        with self.assertRaisesRegex(ValueError, "missing samples/laps"):
            analyze_local_sqlite(self.path)


if __name__ == "__main__":
    unittest.main()
