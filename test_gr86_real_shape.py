"""Synthetic fixtures matching the GR86 garage HTML structure observed in exports.

These are NOT the driver's real setup files and do not establish legal
ranges, maximums, tech passing, click direction or simulation physics.
"""
import unittest

from garage_autolearn import assess_setting
from garage_control_catalog import (
    catalog_setup, classify_field, compare_export_catalogs, draft_legal_profile,
)
from iracing_setup_export import parse_export
from v8_garage_profiles import fixed_control, validated_options


SYNTHETIC_GR86 = """<!DOCTYPE HTML>
<html><head><meta name="GENERATOR" content="iRacing.com Simulator"></head>
<body><h2>iRacing.com Motorsport Simulations<br>
toyotagr86 setup: synthetic_baseline<br>
track: synthetic islandhistoric</h2>
<h2><u>TIRE TYPE:</u></h2>
Tire type:<u>Dry</u><br>
<h2><u>LEFT FRONT:</u></h2>
Starting pressure:<u>24.0 psi</u><br>
Last hot pressure:<u>25.0 psi</u><br>
Last temps O M I:<u>116F</u><br><u>117F</u><br><u>118F</u><br>
Tread remaining:<u>100%</u><br><u>100%</u><br><u>100%</u><br>
<h2><u>RIGHT FRONT:</u></h2>
Starting pressure:<u>24.0 psi</u><br>
<h2><u>LEFT REAR:</u></h2>
Starting pressure:<u>25.0 psi</u><br>
<h2><u>RIGHT REAR:</u></h2>
Starting pressure:<u>25.0 psi</u><br>
<h2><u>FRONT:</u></h2>
ARB size:<u>Soft</u><br>ARB setting:<u>1</u><br>
Toe-in:<u>-5/64"</u><br>Bump Rubber Length<u>0.700</u><br>
Cross weight:<u>50.0%</u><br>Nose weight:<u>53.9%</u><br>
<h2><u>LEFT FRONT:</u></h2>
Corner weight:<u>800 lbs</u><br>
Ride height:<u>4.5 in</u><br>Fender height:<u>23.2 in</u><br>
Spring rate:<u>300 lbs/in</u><br>Spring perch offset:<u>3.40"</u><br>
Bump stiffness:<u>+3 clicks</u><br>
Rebound stiffness:<u>+22 clicks</u><br>Camber:<u>-3.9 deg</u><br>
<h2><u>LEFT REAR:</u></h2>
Spring rate:<u>300 lbs/in</u><br>
<h2><u>IN-CAR DIALS:</u></h2>
Brake pressure bias:<u>50.0%</u><br>
Brake pads:<u>High friction</u><br>
ABS Setting:<u>2 (ABS)</u><br>
TC Setting:<u>1 (TC)</u><br>
<h2><u>RIGHT FRONT:</u></h2>
Spring rate:<u>300 lbs/in</u><br>
<h2><u>RIGHT REAR:</u></h2>
Spring rate:<u>300 lbs/in</u><br>
<h2><u>REAR:</u></h2>
Fuel level:<u>13.0 gal</u><br>ARB size:<u>Soft</u><br>
ARB setting:<u>1</u><br>Wing setting:<u>15</u><br>
<h2><u>Notes:</u></h2>Historical notes not a legal range.
</body></html>"""


class RealShapeGR86Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = parse_export(SYNTHETIC_GR86)
        cls.catalog = catalog_setup(
            cls.baseline["setup"], car=cls.baseline["car"],
            track=cls.baseline["track"])

    def test_tire_type_and_in_car_dials_survive_parsing(self):
        data = self.baseline["setup"]
        self.assertEqual(data["Tires"]["General"]["TireType"], "Dry")
        dials = data["Chassis"]["InCarDials"]
        self.assertEqual(dials["BrakePressureBias"], "50.0%")
        self.assertEqual(dials["BrakePads"], "High friction")
        self.assertEqual(dials["ABSSetting"], "2 (ABS)")
        self.assertEqual(dials["TCSetting"], "1 (TC)")

    def test_colonless_bump_rubber_length_not_appended_to_toe(self):
        front = self.baseline["setup"]["Chassis"]["Front"]
        self.assertEqual(front["ToeIn"], '-5/64"')
        self.assertEqual(front["BumpRubberLength"], "0.700")
        self.assertEqual(front["CrossWeight"], "50.0%")

    def test_tire_temperature_triplet_preserved(self):
        tire = self.baseline["setup"]["Tires"]["LeftFront"]
        self.assertEqual(tire["LastTempsOMI"], ["116F", "117F", "118F"])
        self.assertEqual(tire["TreadRemaining"], ["100%", "100%", "100%"])

    def test_ordered_tire_readouts_are_in_catalog_not_tunable(self):
        item = next(
            x for x in self.catalog["fields"]
            if x["path"] == ["Tires", "LeftFront", "LastTempsOMI"])
        self.assertEqual(item["value"], "116F | 117F | 118F")
        self.assertEqual(item["kind"], "readout")
        self.assertNotIn(
            item["path"], [x["path"] for x in draft_legal_profile(self.catalog)["options"]])

    def test_fixed_bias_not_in_proposed_options(self):
        path = ("Chassis", "InCarDials", "BrakePressureBias")
        self.assertIsNotNone(fixed_control("toyotagr86", path))
        bias = next(item for item in self.catalog["fields"] if item["path"] == list(path))
        self.assertEqual(bias["kind"], "fixed_control")
        self.assertFalse(bias["editable"])
        draft = draft_legal_profile(self.catalog)
        self.assertNotIn(list(path), [item["path"] for item in draft["options"]])
        block = assess_setting("toyotagr86", path, "50.0%", "51.0%")
        self.assertEqual(block["status"], "blocked")

    def test_real_gr86_families_classified(self):
        examples = {
            ("Tires", "LeftFront", "StartingPressure"): ("control_candidate", "Tire starting pressure"),
            ("Chassis", "Front", "ARBSize"): ("control_candidate", "Anti-roll bar"),
            ("Chassis", "Front", "ARBSetting"): ("control_candidate", "Anti-roll bar"),
            ("Chassis", "Front", "BumpRubberLength"): ("control_candidate", "Bump rubber length"),
            ("Chassis", "LeftFront", "BumpStiffness"): ("control_candidate", "Damper compression"),
            ("Chassis", "LeftFront", "ReboundStiffness"): ("control_candidate", "Damper rebound"),
            ("Chassis", "InCarDials", "TcSetting"): ("control_candidate", "Traction control setting"),
            ("Chassis", "InCarDials", "AbsSetting"): ("control_candidate", "ABS setting"),
            ("Chassis", "LeftFront", "FenderHeight"): ("readout", None),
            ("Chassis", "Front", "NoseWeight"): ("readout", None),
            ("Tires", "LeftFront", "TreadRemaining"): ("readout", None),
        }
        for path, expected in examples.items():
            with self.subTest(path=path):
                desc = classify_field("toyotagr86", path)
                self.assertEqual((desc["kind"], desc["family"]), expected)

    def test_untrusted_profile_cannot_promote_fender_height_readout(self):
        path = ("Chassis", "LeftFront", "FenderHeight")
        choices = [{"path": list(path), "values": ["23.2 in", "23.1 in"],
                    "origin": "user_verified_current_open_garage"}]
        self.assertEqual(
            validated_options("toyotagr86", self.baseline["setup"],
                              choices, open_setup=True), ())

    def test_distinguish_actual_controls_from_coupled_readouts(self):
        changed = (SYNTHETIC_GR86
                   .replace("0.700", "0.800")
                   .replace("50.0%</u><br>Nose", "50.5%</u><br>Nose")
                   .replace("1 (TC)", "0 (TC)")
                   .replace("4.5 in", "4.2 in"))
        second = parse_export(changed)
        result = compare_export_catalogs(
            self.catalog, catalog_setup(second["setup"], car=second["car"],
                                        track=second["track"]))
        self.assertEqual(result["potential_control_changes"], 2)
        self.assertEqual(result["dependent_readout_changes"], 2)
        self.assertEqual(len(result["warnings"]), 1)
        self.assertFalse(result["legal_increment_inferred"])
        self.assertFalse(result["tech_legal_verified"])
        self.assertTrue(all(x["kind"] != "fixed_control" for x in result["changes"]))


if __name__ == "__main__":
    unittest.main()
