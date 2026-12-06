"""Synthetic GR86 offline regression tests; never real car laps or legal click data."""
import unittest

from iracing_setup_export import parse_export
from test_iracing_setup_export import SYNTHETIC
from test_recorded_setup_engine import telemetry_ibt
from v8_garage_profiles import car_id, field_evidence, fixed_control, validated_options
from garage_control_catalog import catalog_setup, compare_export_catalogs, draft_legal_profile
from garage_sheet import suggested_rows
from recorded_setup_engine import analyze_ibt_file, recommendation_report
from offline_setup_builder import build_from_export
from setup_engineering import what_if_trials, readable_engineering_report
from setup_engine import recommendation

GR86 = "toyotagr86"
# Synthetic parser fixture only; NOT a representation of the 2026 GR86 garage.
GR86_EXPORT = SYNTHETIC.replace(
    "v8supercars holden2014", GR86
).replace("53.9%", "50.0%")


class GR86OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = parse_export(GR86_EXPORT)
        cls.catalog = catalog_setup(
            cls.document["setup"], car=cls.document["car"],
            track=cls.document["track"],
        )

    def test_resolves_iracing_path_and_human_name(self):
        for name in ("toyotagr86", "Toyota GR86", "Toyota GR86 Cup", "GR86"):
            self.assertEqual(car_id(name), "toyota_gr86")
        self.assertIsNone(car_id("Toyota GR Supra GT4"))
        self.assertEqual(self.document["track"], "testtrack full")

    def test_gr86_does_not_inherit_legacy_v8_documented_status(self):
        path = ("Chassis", "LeftFront", "SpringRate")
        self.assertEqual(field_evidence(GR86, path)["status"], "unverified")
        self.assertEqual(
            field_evidence("v8supercars holden2014", path)["status"],
            "historically_documented_live_unverified",
        )

    def test_locked_brake_bias_is_visible_but_not_editable(self):
        path = ("Chassis", "Front", "BrakePressureBias")
        self.assertEqual(fixed_control(GR86, path)["value"], "50%")
        self.assertEqual(field_evidence(GR86, path)["status"], "fixed_non_adjustable")
        item = next(x for x in self.catalog["fields"] if tuple(x["path"]) == path)
        self.assertEqual(item["kind"], "fixed_control")
        self.assertEqual(item["value"], "50.0%")
        self.assertIs(item["editable"], False)
        self.assertEqual(item["fixed_value"], "50%")
        self.assertEqual(self.catalog["fixed_controls"], 1)
        self.assertNotIn(path, [tuple(x["path"]) for x in draft_legal_profile(self.catalog)["options"]])

    def test_locked_bias_never_accepted_from_spoofed_verified_choices(self):
        doc = self.document
        setting = ("Chassis", "Front", "BrakePressureBias")
        choices = [{"path": list(setting), "values": ["49.5%", "50.0%", "50.5%"],
                    "origin": "user_verified_current_open_garage"}]
        self.assertEqual(validated_options(GR86, doc["setup"], choices, open_setup=True), ())
        report = build_from_export(
            doc, goal="stable", options=choices,
            open_setup=True, supported_topics=["braking_stability"],
        )
        self.assertEqual(report["changes"], [])
        self.assertEqual(report["verified_controls"], 0)
        engineered = what_if_trials(
            doc["setup"], car=GR86, track=doc["track"],
            profile={"car_id": "toyota_gr86", "track": doc["track"],
                     "verified_current_session": True, "session_open": True,
                     "options": choices},
        )
        self.assertFalse(engineered["what_if_trials"])

    def test_no_brake_bias_in_diagnostic_garage_highlights(self):
        rows = suggested_rows(
            self.document["setup"],
            [{"setting": "Braking stability", "signal": "synthetic"}], car=GR86,
        )
        selected = [r for group in rows.values() for r in group if r["reason"]]
        self.assertEqual(selected, [])

    def test_legacy_holden_does_not_inherit_gr86_lock(self):
        path = ("Chassis", "Front", "BrakePressureBias")
        self.assertIsNone(fixed_control("v8supercars holden2014", path))
        self.assertEqual(
            field_evidence("v8supercars holden2014", path)["family"],
            "brake bias",
        )

    def test_observed_comparison_does_not_infer_click(self):
        alternate = parse_export(GR86_EXPORT.replace("743 lbs/in", "790 lbs/in", 1))
        other = catalog_setup(alternate["setup"], car=alternate["car"], track=alternate["track"])
        result = compare_export_catalogs(self.catalog, other)
        self.assertTrue(result["same_track"])
        self.assertFalse(result["legal_increment_inferred"])
        self.assertEqual(len(result["changes"]), 1)
        self.assertEqual(result["changes"][0]["kind"], "control_candidate")

    def test_synthetic_ibt_replay_same_car_and_track(self):
        report = analyze_ibt_file(
            telemetry_ibt(laps=3, carpath=GR86),
            setup_document=self.document,
        )
        self.assertEqual(report["car"], GR86)
        self.assertEqual(len(report["recording_full_laps"]), 3)
        self.assertEqual(report["historical_2016_legacy_checks"], [])
        self.assertIsNone(report["garage_protocol_audit"])
        self.assertFalse(report["setup_identity_proven_same_as_recording"])
        self.assertFalse(any(
            x["garage_path"] == ["Chassis", "Front", "BrakePressureBias"]
            for x in report["garage_review"]
        ))
        self.assertIn("OFFLINE REPLAY", recommendation_report(report))

    def test_rejects_mismatched_car_and_track(self):
        with self.assertRaisesRegex(ValueError, "car"):
            analyze_ibt_file(
                telemetry_ibt(laps=2, carpath="v8supercars holden2014"),
                setup_document=self.document,
            )
        with self.assertRaisesRegex(ValueError, "track"):
            analyze_ibt_file(
                telemetry_ibt(laps=2, track="different full", carpath=GR86),
                setup_document=self.document,
            )

    def test_offline_engineering_label_and_braking_guidance(self):
        report = what_if_trials(
            self.document["setup"], car=GR86, track=self.document["track"],
        )
        self.assertTrue(report["car_supported"])
        self.assertIn("GR86 OFFLINE ENGINEERING", readable_engineering_report(report))
        advice = recommendation("Unstable under braking", car=GR86)
        self.assertNotEqual(advice["setting"], "Brake bias")
        self.assertIn("locked at 50%", advice["advice"])


if __name__ == "__main__":
    unittest.main()
