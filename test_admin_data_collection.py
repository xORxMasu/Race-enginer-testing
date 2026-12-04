"""Admin / Data read-only collector tests; uses fake local folders, no iRacing."""
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from admin_data_collection import (
    candidate_iracing_roots, find_iracing_root, scan_iracing_data,
    safe_live_summary, public_diagnostics, human_admin_report,
)

class AdminCollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.root = self.home / "Documents" / "iRacing"
        (self.root / "telemetry").mkdir(parents=True)
        (self.root / "setups" / "v8supercars holden2014").mkdir(parents=True)
        self.local = self.home / "AppData" / "RaceEngineer"
        self.local.mkdir(parents=True)
        (self.root / "telemetry" / "private-driver-name_roadatlanta.ibt").write_bytes(b"X"*200)
        (self.root / "setups" / "v8supercars holden2014" / "race.sto").write_bytes(b"not-a-public-format")
        (self.root / "setups" / "v8supercars holden2014" / "garage.htm").write_text("html")
        db = sqlite3.connect(self.local / "telemetry.sqlite3")
        db.execute("CREATE TABLE laps (n INTEGER)")
        db.execute("INSERT INTO laps VALUES (1)")
        db.commit()
        db.close()

    def test_windows_documents_directory(self):
        self.assertEqual(candidate_iracing_roots(self.home, {})[0], self.root)
        self.assertEqual(find_iracing_root(home=self.home, environ={}), self.root)

    def test_onedrive_redirect(self):
        cloud = self.home / "Cloud" / "Documents" / "iRacing"
        (cloud / "telemetry").mkdir(parents=True)
        self.assertEqual(find_iracing_root(home=self.home / "other",
            environ={"OneDrive": str(self.home/"Cloud")}), cloud)

    def test_inventory_counts_without_modifying_files_or_db(self):
        report = scan_iracing_data(self.root, self.local, now=time.time()+40)
        self.assertEqual(report["counts"], {
            "recording": 1, "native_setup": 1, "garage_html": 1
        })
        self.assertEqual(report["local_database"]["tables"]["laps"], 1)
        self.assertFalse(report["files_modified"])
        self.assertFalse(report["external_upload_performed"])
        self.assertEqual(len(report["inventory"]), 3)

    def test_never_read_newly_opened_ibt(self):
        report = scan_iracing_data(self.root, self.local, now=time.time()+2)
        recording = next(item for item in report["inventory"]
                         if item["kind"] == "recording")
        self.assertFalse(recording["ready_for_analysis"])

    def test_existing_ibt_ready_after_finalized(self):
        report = scan_iracing_data(self.root, self.local, now=time.time()+40)
        recording = next(item for item in report["inventory"]
                         if item["kind"] == "recording")
        self.assertTrue(recording["ready_for_analysis"])

    def test_explicit_missing_root_is_not_unbounded_home_scan(self):
        report = scan_iracing_data(self.home / "nonexistent", self.local)
        self.assertFalse(report["iracing_folder_found"])
        self.assertEqual(report["counts"]["recording"], 0)
        self.assertEqual(report["local_database"]["tables"]["laps"], 1)

    def test_weak_public_sdk_cannot_certify_legal_clicks(self):
        live = safe_live_summary({
            "setup": {"Chassis": {"Rear": {"ARBArmSetting": "2"}}},
            "car_path": "v8supercars holden2014",
            "available_variables": ["Speed", "Brake", "DriverUserID"],
        }, True)
        self.assertEqual(live["garage_values_read_from_sdk"], 1)
        self.assertEqual(live["legal_options_from_sdk"], "not_exposed")
        self.assertNotIn("DriverUserID", live["telemetry_channels_available"])

    def test_redacted_export_contains_no_driver_names_or_paths(self):
        scan = scan_iracing_data(self.root, self.local)
        doc = public_diagnostics(scan, {"connected": True, "latest": {
            "car_path": "v8supercars holden2014",
            "car": "Private User",
            "setup": {"Chassis": {"Rear": {"ARBArmSetting": "2"}}},
            "available_variables": ["Speed", "DriverUserID"],
        }})
        encoded = json.dumps(doc)
        self.assertNotIn("private-driver-name", encoded)
        self.assertNotIn(str(self.home), encoded)
        self.assertNotIn("Private User", encoded)
        self.assertNotIn("DriverUserID", encoded)
        self.assertFalse(doc["raw_telemetry_included"])
        self.assertFalse(doc["native_setup_bytes_included"])

    def test_admin_report_displays_missing_legal_options(self):
        report = human_admin_report(scan_iracing_data(self.root, self.local))
        self.assertIn("Garage legal range/click mapping: NOT EXPOSED", report)
        self.assertIn("Garage", report)

if __name__ == "__main__":
    unittest.main()
