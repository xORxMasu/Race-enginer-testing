"""Synthetic export fixtures; no user-uploaded setup data is committed."""
import unittest

from iracing_setup_export import parse_export
from v8_garage_profiles import car_id, field_evidence

SYNTHETIC = """<!DOCTYPE HTML>
<html><head><meta name="GENERATOR" content="iRacing.com Simulator"></head><body>
<h2 align="center">iRacing.com Motorsport Simulations<br>
v8supercars holden2014 setup: example<br>
track: testtrack full</h2><br>
<h2><u>LEFT FRONT:</u></h2>
Cold pressure:<u>20.5 psi</u><br>
Last hot pressure:<u>23.4 psi</u><br>
Last temps O M I:<u>172F</u><br><u>181F</u><br><u>190F</u><br>
<h2><u>RIGHT FRONT:</u></h2>
Cold pressure:<u>20.5 psi</u><br>
<h2><u>FRONT:</u></h2>
Brake pressure bias:<u>53.9%</u><br>
ARB arm setting:<u>1</u><br>
<h2><u>LEFT FRONT:</u></h2>
Ride height:<u>4.43 in</u><br>
Shock deflection:<u>2.01 in</u><br>of <u>5.51 in</u><br>
Spring rate:<u>743 lbs/in</u><br>
LS comp damping:<u>5 clicks</u><br>
HS rbd damping:<u>7 clicks</u><br>
<h2><u>RIGHT FRONT:</u></h2>
Spring rate:<u>743 lbs/in</u><br>
<h2><u>REAR:</u></h2>
Wing setting:<u>22.5 deg</u><br>
<h2><u>Notes:</u></h2></body></html>
"""


class IRacingHtmlExportTests(unittest.TestCase):
    def setUp(self):
        self.document = parse_export(SYNTHETIC)

    def test_recognizes_native_car_identifier(self):
        self.assertEqual(car_id(self.document["car"]), "holden_vf_2014")
        self.assertEqual(car_id("v8supercars ford2014"), "ford_fg_2014")
        self.assertEqual(self.document["track"], "testtrack full")
        self.assertEqual(self.document["setup_name"], "example")

    def test_duplicate_tire_and_chassis_headings_not_lost(self):
        self.assertIn("LeftFront", self.document["setup"]["Tires"])
        self.assertIn("LeftFront", self.document["setup"]["Chassis"])
        self.assertEqual(
            self.document["setup"]["Chassis"]["LeftFront"]["SpringRate"],
            "743 lbs/in",
        )

    def test_multi_value_readouts_and_shock_limit(self):
        tire = self.document["setup"]["Tires"]["LeftFront"]
        self.assertEqual(tire["LastTempsOMI"], ["172F", "181F", "190F"])
        chassis = self.document["setup"]["Chassis"]["LeftFront"]
        self.assertEqual(chassis["ShockDeflection"], "2.01 in")
        self.assertEqual(chassis["ShockDeflectionLimit"], "5.51 in")
        self.assertEqual(chassis["LSCompDamping"], "5 clicks")

    def test_export_does_not_certify_legal_choices(self):
        self.assertFalse(self.document["legal_values_verified"])
        evidence = field_evidence(
            self.document["car"], ("Chassis", "LeftFront", "RideHeight")
        )
        self.assertEqual(evidence["status"], "measurement_or_unknown")

    def test_invalid_source_rejected(self):
        with self.assertRaises(ValueError):
            parse_export("<html><h2>Blog</h2></html>")


if __name__ == "__main__":
    unittest.main()
