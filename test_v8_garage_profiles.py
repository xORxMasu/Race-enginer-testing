"""Safety regression tests for the 2014 V8 cars' garage fields."""
import unittest

from v8_garage_profiles import car_id, field_evidence, validated_options

HOLDEN = "V8 Supercar Holden VF Commodore - 2014"
FORD = "V8 Supercar Ford FG Falcon - 2014"


class V8GarageProfileTests(unittest.TestCase):
    def test_car_resolution(self):
        self.assertEqual(car_id(HOLDEN), "holden_vf_2014")
        self.assertEqual(car_id(FORD), "ford_fg_2014")
        self.assertIsNone(car_id("Porsche 911 GT3 R"))

    def test_readouts_never_authorize_adjustment(self):
        for leaf in ("RideHeight", "LastHotPressure", "LastTemps",
                     "CornerWeight", "ShockDeflection"):
            for car in (HOLDEN, FORD):
                self.assertEqual(
                    field_evidence(car, ("Chassis", "LeftFront", leaf))["status"],
                    "measurement_or_unknown",
                )

    def test_documented_is_not_live_verified(self):
        for car in (HOLDEN, FORD):
            x = field_evidence(car, ("Chassis", "LeftFront", "SpringPerchOffset"))
            self.assertEqual(x["status"], "historically_documented_live_unverified")
            self.assertIsNone(x["legal_values"])

    def test_unknown_numeric_field_not_treated_as_control(self):
        self.assertIsNone(
            field_evidence(HOLDEN, ("Chassis", "Front", "SpringDerivedLoad"))["family"]
        )

    def test_explicit_current_session_options_required(self):
        setup = {"Chassis": {"LeftFront": {"SpringRate": "300 N/mm"}}}
        option = {"path": ["Chassis", "LeftFront", "SpringRate"],
                  "values": ["250 N/mm", "300 N/mm", "350 N/mm"],
                  "origin": "user_verified_current_open_garage"}
        self.assertEqual(validated_options(HOLDEN, setup, [option]), ())
        self.assertEqual(validated_options("Unrelated Car", setup, [option], open_setup=True), ())
        good = validated_options(HOLDEN, setup, [option], open_setup=True)
        self.assertEqual(len(good), 1)
        self.assertEqual(good[0].values[1], "300 N/mm")

    def test_untrusted_option_origin_and_measurements_rejected(self):
        setup = {"Chassis": {"Front": {"SpringRate": "300 N/mm",
                                       "RideHeight": "54 mm"}}}
        entries = [
            {"path": ["Chassis", "Front", "SpringRate"],
             "values": ["250 N/mm", "300 N/mm"],
             "origin": "copied_from_web"},
            {"path": ["Chassis", "Front", "RideHeight"],
             "values": ["52 mm", "54 mm"],
             "origin": "user_verified_current_open_garage"},
        ]
        self.assertEqual(validated_options(FORD, setup, entries, open_setup=True), ())

    def test_existing_value_must_be_in_legal_options(self):
        setup = {"Chassis": {"Front": {"SpringRate": "300 N/mm"}}}
        entry = {"path": ["Chassis", "Front", "SpringRate"],
                 "values": ["250 N/mm", "350 N/mm"],
                 "origin": "user_verified_current_open_garage"}
        self.assertEqual(validated_options(FORD, setup, [entry], open_setup=True), ())


if __name__ == "__main__":
    unittest.main()
