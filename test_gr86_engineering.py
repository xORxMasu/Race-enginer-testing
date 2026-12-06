"""GR86 live SDK tech status, phase-quality, observed options and linked A/B.

Fixtures are synthetic. Production telemetry is never committed to GitHub.
"""
from copy import deepcopy
import sqlite3
import unittest

from garage_tech import GarageTechMonitor, setup_fingerprint, extract_tech_result
from gr86_phase_engine import analyze_phases, phase_report
from gr86_experiment_engine import build_observed_gr86_trials, trial_plan_report
from experiment_history import (
    LapEvidenceTracker, create_experiment_tables, record_completed_lap,
    linked_results, linked_results_report,
)
from test_gr86_real_shape import SYNTHETIC_GR86
from iracing_setup_export import parse_export


def setup(rate="300 lbs/in", lf_height="4.5 in"):
    return {"Chassis": {
        "InCarDials": {"BrakePressureBias": "50.0%"},
        "LeftFront": {"SpringRate": rate, "RideHeight": lf_height},
        "RightFront": {"SpringRate": rate, "RideHeight": "4.6 in"},
    }}


def driver_result(passed=True):
    return {"DriverSetupName": "current.sto", "DriverSetupLoadTypeName": "user",
            "DriverSetupPassedTech": 1 if passed else 0}


class TechInspectionTests(unittest.TestCase):
    def test_real_sdk_pass_fail_and_missing_not_coerced(self):
        self.assertEqual(extract_tech_result(driver_result(True))["status"], "passed")
        self.assertEqual(extract_tech_result(driver_result(False))["status"], "failed")
        self.assertEqual(extract_tech_result({})["status"], "unknown")
        self.assertEqual(extract_tech_result({"DriverSetupPassedTech": "false",
            "DriverSetupName": "active"})["status"], "unknown")
        self.assertEqual(extract_tech_result({"DriverSetupPassedTech": 0})["status"], "unknown")
        self.assertEqual(extract_tech_result({"DriverSetupPassedTech": 0,
            "DriverSetupLoadTypeName": "invalid"})["status"], "unknown")

    def test_readouts_do_not_change_exact_setup_fingerprint(self):
        a = setup()
        b = setup(lf_height="4.3 in")
        one = setup_fingerprint("toyotagr86", "oulton islandhistoric", a,
                                version="2026", ruleset="open")
        self.assertEqual(one, setup_fingerprint("toyotagr86",
            "oulton islandhistoric", b, version="2026", ruleset="open"))
        self.assertNotEqual(one, setup_fingerprint("toyotagr86",
            "oulton islandhistoric", setup("250 lbs/in"),
            version="2026", ruleset="open"))
        self.assertNotEqual(one, setup_fingerprint("toyotagr86",
            "oulton islandhistoric", a, version="2027", ruleset="open"))

    def test_failed_tech_readout_contrast_not_called_caused_by_ride_height(self):
        tech = GarageTechMonitor()
        kwargs = dict(car="toyotagr86", track="oulton islandhistoric",
                      session=9, version="2026", ruleset="open")
        passed = tech.observe(driver_info=driver_result(True), setup=setup(), **kwargs)
        self.assertEqual(passed["status"], "passed")
        failed = tech.observe(driver_info=driver_result(False),
                              setup=setup("250 lbs/in", "4.1 in"), **kwargs)
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["ride_height_contrasts"])
        self.assertFalse(failed["ride_height_contrasts"][0]["is_proven_failure_cause"])
        self.assertFalse(failed["specific_illegal_setting_known"])
        self.assertFalse(tech.observe(driver_info={}, setup=setup(), **kwargs)["status"] == "failed")
        self.assertFalse(GarageTechMonitor().observe(driver_info=driver_result(False),
                         setup=setup(), **kwargs)["ride_height_contrasts"])

    def test_new_session_does_not_use_previous_pass_baseline(self):
        tech = GarageTechMonitor()
        t = dict(car="toyotagr86", track="oulton islandhistoric",
                 version="2026", ruleset="open")
        tech.observe(driver_info=driver_result(True), setup=setup(), session=1, **t)
        failed = tech.observe(driver_info=driver_result(False),
            setup=setup("250 lbs/in", "4.1 in"), session=2, **t)
        self.assertEqual(failed["ride_height_contrasts"], [])


def make_phase_records(lap_count=3, *, incidents_on=None):
    out = []
    for lap in range(1, lap_count+1):
        for i in range(240):
            p = i / 239
            phase = ("brake" if p < 0.3 else
                     "coast" if p < 0.6 else "power")
            t = {
                "Lap": lap, "LapDistPct": p,
                "IsOnTrack": True, "OnPitRoad": False, "Speed": 28.,
                "SteeringWheelAngle": .42,
                "YawRate": .22, "LatAccel": 7.8,
                "Brake": .41 if phase=="brake" else 0.0,
                "Throttle": .12 if phase=="coast" else
                            .78 if phase=="power" else .02,
                "PlayerCarMyIncidentCount":
                    1 if incidents_on==lap and i > 90 else 0,
                "LFshockVel": .10, "RFshockVel": -.13,
                "LRshockVel": .08, "RRshockVel": -.12,
            }
            if i == 55 and lap == 2:
                t["LatAccel"] = 1000.0  # corrupt spike not plausible grip
            out.append(("session-one", lap*1000+i*.1, "testtrack full", t))
    return out


class PhaseEngineeringTests(unittest.TestCase):
    def test_requires_three_complete_clean_laps(self):
        r = analyze_phases(make_phase_records(3))
        self.assertEqual(r["qualified_clean_laps"], 3)
        self.assertGreater(r["phase_event_total"], 0)
        self.assertGreater(r["quality_gated_phase_events"], 0)
        self.assertIn("braking_turn", r["phase_distribution"])
        self.assertFalse(r["confirmed_understeer"])
        self.assertFalse(r["confirmed_oversteer"])
        self.assertFalse(r["wheel_slip_measured"])
        self.assertIn("GR86 PHASE-AWARE", phase_report(r))

    def test_insufficient_laps_or_incidents_reject_recurrence(self):
        a = analyze_phases(make_phase_records(2))
        self.assertGreater(a["preliminary_phase_events"], 0)
        self.assertEqual(a["quality_gated_phase_events"], 0)
        b = analyze_phases(make_phase_records(3, incidents_on=2))
        self.assertEqual(b["qualified_clean_laps"], 2)
        self.assertGreater(b["preliminary_phase_events"], 0)
        self.assertEqual(b["quality_gated_phase_events"], 0)
        self.assertEqual(b["excluded_lap_counts"]["incident_lap"], 1)
        one = analyze_phases(make_phase_records(1))
        self.assertEqual(one["phase_event_total"], 0)

    def test_no_fabricated_phases_from_missing_channels(self):
        records = make_phase_records(3)
        for _,_,_,t in records:
            t["YawRate"] = None
        r = analyze_phases(records)
        self.assertEqual(r["phase_event_total"], 0)


class ObservedReferenceExperiments(unittest.TestCase):
    def setUp(self):
        self.base = deepcopy(parse_export(SYNTHETIC_GR86))
        self.modified = deepcopy(parse_export(SYNTHETIC_GR86))
        self.modified["setup_name"] = "synthetic_modified"
        chassis = self.modified["setup"]["Chassis"]
        chassis["LeftFront"]["SpringRate"] = "250 lbs/in"
        chassis["RightFront"]["SpringRate"] = "250 lbs/in"
        chassis["InCarDials"]["TCSetting"] = "0 (TC)"
        chassis["LeftFront"]["RideHeight"] = "4.1 in"

    def test_exact_paired_springs_one_experiment_and_tc_held(self):
        plan = build_observed_gr86_trials(self.base, self.modified)
        self.assertEqual(plan["controls_different"], 3)
        self.assertEqual(plan["trial_count"], 1)
        pair = plan["trials"][0]
        self.assertEqual(pair["system"], "Spring rate")
        self.assertEqual(pair["grouping"], "symmetrical_axle_pair")
        self.assertEqual(len(pair["changes"]), 2)
        self.assertEqual(pair["changes"][0]["current"], "250 lbs/in")
        self.assertEqual(pair["changes"][0]["test"], "300 lbs/in")
        self.assertFalse(pair["is_verified_legal_click"])
        self.assertFalse(pair["tech_pass_verified"])
        self.assertFalse(plan["telemetry_identity_confirmed_same_layout"])
        self.assertEqual(len(plan["unverified_dials"]), 1)
        self.assertIn("CURRENT", trial_plan_report(plan).upper())

    def test_telemetry_track_alias_not_guessed(self):
        evidence = {"phase_events": [{
            "track": "Test Track Full Display", "phase": "coast_turn",
            "quality": "repeatable_phase_observation",
        }]}
        plan = build_observed_gr86_trials(self.base, self.modified,
                                         phase_evidence=evidence)
        self.assertFalse(plan["telemetry_identity_confirmed_same_layout"])

    def test_mismatch_track_rejected(self):
        self.modified["track"] = "different layout"
        with self.assertRaisesRegex(ValueError, "same track"):
            build_observed_gr86_trials(self.base, self.modified)


class AutomaticLapLinkageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_experiment_tables(self.db)
        self.tracker = LapEvidenceTracker()
        self.kwargs = dict(car="toyotagr86", track="oulton islandhistoric",
                           session=4, build="2026", ruleset="open")

    def capture(self, lap, current, *, incident_on=None, tech="passed"):
        for i in range(150):
            t = {
                "Lap": lap, "LapDistPct": i/149,
                "IsOnTrack": True, "OnPitRoad": False,
                "PlayerCarMyIncidentCount": 1 if incident_on is not None and i >= incident_on else 0
            }
            self.tracker.sample(setup=current, telemetry=t,
                                tech_status=tech, **self.kwargs)
        return self.tracker.finalize(lap)

    def test_four_clean_laps_linked_exact_setup_change(self):
        before, after = setup(), setup("250 lbs/in")
        for lap, setting, seconds in [
            (1, before, 102.5),(2, before, 102.1),
            (3, after, 101.8),(4, after, 101.6)]:
            evidence = self.capture(lap, setting)
            self.assertTrue(evidence["eligible"])
            self.assertTrue(record_completed_lap(self.db, evidence=evidence,
                summary={"lap":lap, "time":seconds}, clock=lap))
        report = linked_results(self.db, **self.kwargs)
        self.assertEqual(report["status"], "measured_ab_comparison_not_causal")
        self.assertLess(report["after_minus_before_seconds"], 0)
        self.assertFalse(report["handling_improvement_proven"])
        self.assertIn("OBSERVED NOT CAUSAL", linked_results_report(report))

    def test_failed_incident_or_mutated_setup_invalid(self):
        incident = self.capture(1, setup(), incident_on=72)
        self.assertFalse(incident["eligible"])
        self.assertFalse(record_completed_lap(self.db, evidence=incident,
            summary={"lap":1, "time":100}))
        for i in range(150):
            self.tracker.sample(setup=setup() if i < 70 else setup("250 lbs/in"),
                telemetry={"Lap":2, "LapDistPct":i/149,"IsOnTrack":True,
                           "OnPitRoad":False,"PlayerCarMyIncidentCount":0},
                tech_status="passed", **self.kwargs)
        self.assertEqual(self.tracker.finalize(2)["reason"], "setup_changed_during_lap")

    def test_unknown_tech_blocks_strong_comparison(self):
        before, after = setup(), setup("250 lbs/in")
        for lap, setting in [(1,before),(2,before),(3,after),(4,after)]:
            evidence = self.capture(lap, setting, tech="unknown")
            record_completed_lap(self.db, evidence=evidence,
                summary={"lap":lap, "time":100+lap}, clock=lap)
        r = linked_results(self.db, **self.kwargs)
        self.assertEqual(r["status"], "tech_pass_not_verified_for_all_laps")

    def test_mixed_setting_changes_not_called_one_experiment(self):
        base = setup()
        modified = setup("250 lbs/in")
        modified["Chassis"]["InCarDials"]["TCSetting"] = "0 (TC)"
        for lap, setting in [(1,base),(2,base),(3,modified),(4,modified)]:
            evidence = self.capture(lap, setting)
            record_completed_lap(self.db, evidence=evidence,
                summary={"lap":lap,"time":100+lap}, clock=lap)
        r = linked_results(self.db, **self.kwargs)
        self.assertEqual(r["status"], "multiple_or_unattributed_control_changes")


if __name__ == "__main__":
    unittest.main()
