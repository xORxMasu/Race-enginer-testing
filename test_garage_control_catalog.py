"""Evidence audit tests using synthetic Holden exports, never invented legal ranges."""
import json
from pathlib import Path
import tempfile
import unittest

from garage_control_catalog import (
    catalog_setup, classify_field, compare_export_catalogs,
    draft_legal_profile, export_catalog_bundle,
)
from test_iracing_setup_export import SYNTHETIC
from iracing_setup_export import parse_export

CAR = "v8supercars holden2014"
class GarageCatalogTests(unittest.TestCase):
    def setUp(self):
        self.document = parse_export(SYNTHETIC)
        self.catalog = catalog_setup(
            self.document["setup"], car=self.document["car"],
            track=self.document["track"], setup_name=self.document["setup_name"],
        )

    def test_every_export_field_has_exact_path_and_observed_value(self):
        self.assertEqual(self.catalog["field_count"], 13)
        assert all(isinstance(x["path"], list) and x["value"] for x in self.catalog["fields"])
        spring = next(x for x in self.catalog["fields"] if x["path"] == [
            "Chassis", "LeftFront", "SpringRate"
        ])
        self.assertEqual(spring["value"], "743 lbs/in")
        self.assertEqual(spring["family"], "Spring rate")
        self.assertEqual(spring["kind"], "control_candidate")
        self.assertFalse(spring["legal_choices_verified"])

    def test_post_run_readouts_not_editable(self):
        for path in [
            ("Tires", "LeftFront", "LastHotPressure"),
            ("Tires", "LeftFront", "LastTempsOMI"),
            ("Chassis", "LeftFront", "RideHeight"),
            ("Chassis", "LeftFront", "ShockDeflection"),
            ("Chassis", "LeftFront", "ShockDeflectionLimit"),
        ]:
            with self.subTest(path=path):
                x = classify_field(CAR, path)
                self.assertEqual(x["kind"], "readout")

    def test_draft_explicitly_unverified_and_has_no_ranges(self):
        draft = draft_legal_profile(self.catalog)
        self.assertIs(draft["verified_current_session"], False)
        self.assertIs(draft["session_open"], False)
        self.assertIsNone(draft["session_num"])
        self.assertEqual(len(draft["options"]), self.catalog["control_candidates"])
        self.assertTrue(all(x["values"] == [] for x in draft["options"]))
        self.assertTrue(all(x["origin"] == "unverified_export_draft" for x in draft["options"]))
        self.assertTrue(all(x["stiffness_direction"] is None for x in draft["options"]))

    def test_audit_does_not_authorize_offline_builder_numeric(self):
        from offline_setup_builder import build_from_export
        draft = draft_legal_profile(self.catalog)
        result = build_from_export(
            self.document, options=draft["options"], open_setup=True,
            supported_topics=["braking_stability"],
        )
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["verified_controls"], 0)

    def test_two_exports_are_observations_not_inferred_click_ranges(self):
        other = parse_export(SYNTHETIC.replace("743 lbs/in", "760 lbs/in", 1))
        observed = compare_export_catalogs(
            self.catalog, catalog_setup(
                other["setup"], car=other["car"], track=other["track"],
            )
        )
        self.assertFalse(observed["legal_increment_inferred"])
        self.assertEqual(len(observed["changes"]), 1)
        self.assertEqual(observed["changes"][0]["kind"], "control_candidate")
        self.assertEqual(observed["changes"][0]["before"], "743 lbs/in")

    def test_different_car_comparison_forbidden(self):
        other = catalog_setup(self.document["setup"], car="v8supercars ford2014")
        with self.assertRaises(ValueError):
            compare_export_catalogs(self.catalog, other)

    def test_disk_bundle_can_be_inspected_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "garage-audit.json"
            data = export_catalog_bundle(self.document, path)
            self.assertEqual(json.loads(path.read_text("utf-8"))["catalog"], data["catalog"])
            self.assertEqual(data["review_draft"]["verified_current_session"], False)
            self.assertEqual(data["catalog"]["car_id"], "holden_vf_2014")

    def test_unknown_controls_not_fabricated(self):
        entry = classify_field(CAR, ("Chassis", "Front", "QuantumAdjustment"))
        self.assertEqual(entry["kind"], "unknown")
        self.assertIsNone(entry["family"])


if __name__ == "__main__":
    unittest.main()
