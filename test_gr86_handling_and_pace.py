"""GR86 source-backed tuning logic and local team pace comparison regressions."""
from copy import deepcopy
import csv
import tempfile
from pathlib import Path
import unittest

from gr86_handling_knowledge import (
    SYMPTOMS, RULES, recommend_manual_backed, readable_handling_result,
)
from pace_benchmarks import PaceBenchmarks, parse_lap_seconds, readable_pace
from iracing_setup_export import parse_export
from test_gr86_real_shape import SYNTHETIC_GR86


def test_setup():
    doc=parse_export(SYNTHETIC_GR86)
    setup=doc["setup"]
    setup["Chassis"]["RightFront"]["BumpStiffness"] = "+3 clicks"
    setup["Chassis"]["LeftFront"]["BumpStiffness"] = "+3 clicks"
    setup["Chassis"]["LeftFront"]["ReboundStiffness"] = "+7 clicks"
    setup["Chassis"]["RightFront"]["ReboundStiffness"] = "+7 clicks"
    setup["Chassis"]["LeftRear"]["ReboundStiffness"] = "+8 clicks"
    setup["Chassis"]["RightRear"]["ReboundStiffness"] = "+8 clicks"
    setup["Chassis"]["LeftRear"]["BumpStiffness"] = "+5 clicks"
    setup["Chassis"]["RightRear"]["BumpStiffness"] = "+5 clicks"
    setup["Chassis"]["Rear"]["ARBSetting"] = "2"
    setup["Chassis"]["Rear"]["ARBSize"] = "Soft"
    return setup


class GR86KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.setup=test_setup()

    def recommend(self,symptom,**kw):
        return recommend_manual_backed(car="toyotagr86", setup=self.setup,
                                       symptom=symptom, **kw)

    def test_entry_understeer_reduces_front_bump_pair(self):
        r=self.recommend("entry_understeer")
        self.assertEqual(r["status"],"manual_backed_experiments")
        one=r["candidates"][0]
        self.assertEqual(one["rule_id"],"front_bump_entry_understeer")
        self.assertEqual(len(one["changes"]),2)
        self.assertTrue(all(x["expected"]=="+2 clicks" for x in one["changes"]))
        self.assertEqual(one["source_manual_page"],13)
        self.assertFalse(r["actual_handling_fault_proven"])
        self.assertFalse(r["legal_next_click_verified"])
        self.assertIn("manual",readable_handling_result(r).lower())

    def test_entry_oversteer_reduces_rear_rebound(self):
        one=self.recommend("entry_oversteer")["candidates"][0]
        self.assertEqual(one["rule_id"],"rear_rebound_entry_oversteer")
        self.assertTrue(all(x["expected"]=="+7 clicks" for x in one["changes"]))

    def test_mid_corner_rules_have_opposite_arb_direction(self):
        u=self.recommend("mid_understeer")["candidates"][0]
        self.assertEqual(u["rule_id"],"front_arb_mid_understeer")
        self.assertEqual(u["changes"][0]["expected"],"2")
        self.assertFalse(u["changes"][0]["verified_current_garage_option"])
        o=self.recommend("mid_oversteer")["candidates"][0]
        self.assertEqual(o["rule_id"],"rear_arb_mid_oversteer")
        self.assertEqual(o["changes"][0]["expected"],"1")

    def test_acceleration_rules_different_from_entry(self):
        rule=self.recommend("exit_understeer")["candidates"][0]
        self.assertEqual(rule["rule_id"],"front_rebound_exit_understeer")
        self.assertEqual(rule["changes"][0]["expected"],"+8 clicks")

    def test_no_auto_hallucinated_fault(self):
        r=self.recommend("none")
        self.assertEqual(r["candidates"],[])
        self.assertEqual(r["status"],"select_handling_symptom")

    def test_fixed_session_failed_tech_and_unsupported_block(self):
        self.assertEqual(self.recommend("entry_understeer",fixed_session=True)["status"],
                         "fixed_setup_no_adjustments")
        self.assertEqual(self.recommend("entry_understeer",tech_status="failed")["status"],
                         "failed_tech_restore_first")
        other=recommend_manual_backed(car="holdenvf2014",setup=self.setup,
                                       symptom="entry_understeer")
        self.assertEqual(other["status"],"unsupported_car_or_no_setup")

    def test_connected_arb_not_available_or_at_manual_endstop(self):
        self.setup["Chassis"]["Front"]["ARBSize"]="Disconnected"
        self.assertFalse(any(x["family"]=="Anti-roll bar"
                             for x in self.recommend("mid_understeer")["candidates"]))
        self.setup["Chassis"]["Front"]["ARBSize"]="Soft"
        self.setup["Chassis"]["Front"]["ARBSetting"]="3"
        self.assertFalse(any(x["family"]=="Anti-roll bar"
                             for x in self.recommend("mid_understeer")["candidates"]))

    def test_missing_or_asymmetric_damper_reading_cannot_fake_pair(self):
        self.setup["Chassis"]["RightFront"]["BumpStiffness"]="+5 clicks"
        r=self.recommend("entry_understeer")
        self.assertEqual(r["status"],"no_applicable_current_controls")

    def test_2024_manual_is_not_current_physics_or_live_option_certification(self):
        r=self.recommend("mid_oversteer")
        self.assertFalse(r["manual_is_current_sim_physics_verified"])
        self.assertFalse(r["tech_result_for_proposed_value_verified"])
        self.assertFalse(r["legal_next_click_verified"])
        self.assertTrue(r["candidates"][0]["source"].startswith("https://"))
        self.assertNotIn("Brake bias", [x["family"] for x in r["candidates"]])


class PaceBenchmarksTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file=Path(self.tmp.name)/"pace.json"
        self.db=PaceBenchmarks(self.file)
        self.kw={"car_id":"toyota_gr86","track_id":"oultonpark islandhistoric",
                 "session_type":"practice","sim_build":"2026.11","ruleset":"open"}

    def add(self,driver,lap,**kw):
        return self.db.add(driver=driver,lap_time=lap,**dict(self.kw,**kw))

    def test_parses_laptime(self):
        self.assertEqual(parse_lap_seconds("1:29.450"),89.45)
        self.assertEqual(parse_lap_seconds("89.45"),89.45)
        self.assertEqual(parse_lap_seconds(89.45),89.45)
        for value in ("0","nan","-1","1:99.0","abc"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_lap_seconds(value)

    def test_team_median_of_each_persons_best_and_gap(self):
        self.add("Team Alpha","1:29.500")
        self.add("Team Alpha","1:30.800")
        self.add("Team Bravo","1:31.500")
        p=self.db.compare(car_id="toyota_gr86",track_id="oultonpark islandhistoric",
                          sim_build="2026.11",ruleset="open",driver_best=92.2)
        self.assertEqual(p["team_members"],2)
        self.assertAlmostEqual(p["team_target_seconds"],90.5)
        self.assertAlmostEqual(p["gap_to_team_seconds"],1.7)
        self.assertFalse(p["world_record_is_training_goal"])
        self.assertIn("team reference",readable_pace(p).lower())

    def test_leaderboard_is_separately_labeled_not_authenticated(self):
        self.add("Fastest shown on website","1:27.000",source="leaderboard_reference")
        p=self.db.compare(car_id="toyota_gr86",track_id="oultonpark islandhistoric",
                          driver_best=90)
        self.assertIsNone(p["team_target_seconds"])
        self.assertEqual(p["leaderboard_reference_seconds"],87)
        self.assertFalse(p["leaderboard_authenticated"])
        self.assertIn("USER-SUPPLIED",readable_pace(p))
        with self.assertRaisesRegex(ValueError,"cannot self-verify"):
            self.db.add(driver="Fake verified",lap_time=90,verified=True,**self.kw)

    def test_wrong_track_or_build_not_compared(self):
        self.add("Someone","1:28.000")
        self.assertEqual(self.db.compare(car_id="toyota_gr86",
                        track_id="oultonpark full")["matching_entries"],0)
        self.assertEqual(self.db.compare(car_id="toyota_gr86",
                        track_id="oultonpark islandhistoric",
                        sim_build="2027.03")["matching_entries"],0)

    def test_persistence_and_csv_roundtrip(self):
        self.db.set_team("Club 86")
        self.add("Alpha","1:30.125")
        reloaded=PaceBenchmarks(self.file)
        self.assertEqual(reloaded.data["team"],"Club 86")
        path=Path(self.tmp.name)/"export.csv"
        self.db.export_csv(path)
        self.assertIn("1:30.125",path.read_text())
        other=PaceBenchmarks(Path(self.tmp.name)/"other.json")
        count=other.import_csv(path,expected_car="toyota_gr86",
                               expected_track="oultonpark islandhistoric")
        self.assertEqual(count,1)
        self.assertFalse(other.data["entries"][0]["verified_official"])

    def test_csv_invalid_record_is_atomic(self):
        path=Path(self.tmp.name)/"bad.csv"
        path.write_text("driver,lap_time,car_id,track_id,source\n"
                        "One,1:29.5,toyota_gr86,oultonpark islandhistoric,team\n"
                        "Two,invalid,toyota_gr86,oultonpark islandhistoric,team\n")
        with self.assertRaises(ValueError):
            self.db.import_csv(path)
        self.assertEqual(self.db.data["entries"],[])

    def test_unknown_conditions_flagged_not_silent(self):
        self.db.add(driver="A",lap_time=90,car_id="toyota_gr86",
                    track_id="oultonpark islandhistoric", source="team")
        p=self.db.compare(car_id="toyota_gr86",track_id="oultonpark islandhistoric",
                          sim_build="2026.11",ruleset="open")
        self.assertTrue(any("omit" in msg for msg in p["quality_warnings"]))
        self.assertTrue(any("Weather" in msg for msg in p["quality_warnings"]))


if __name__=="__main__":
    unittest.main()
