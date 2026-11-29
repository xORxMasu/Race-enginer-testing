import unittest
from units import (speed_from_mps, speed_from_kmh, fuel_from_liters,
                   temperature_from_c, garage_value, unitized_lap_summary)


class UnitTests(unittest.TestCase):
    def test_live_speed(self):
        self.assertEqual(speed_from_mps(30, "Metric"), "108.0 km/h")
        self.assertEqual(speed_from_mps(30, "US"), "67.1 mph")
        self.assertEqual(speed_from_kmh(100, "US"), "62.1 mph")

    def test_fuel_and_temperature(self):
        self.assertEqual(fuel_from_liters(10, "US"), "2.6 US gal")
        self.assertEqual(temperature_from_c(100, "US"), "212.0 °F")
        self.assertEqual(temperature_from_c(0, "Metric"), "0.0 °C")

    def test_garage_explicit_units_only(self):
        self.assertEqual(garage_value("100 kPa", "US"), "14.5 psi")
        self.assertEqual(garage_value("25.4 mm", "US"), "1.000 in")
        self.assertEqual(garage_value("10 N/mm", "US"), "57.1 lb/in")
        self.assertEqual(garage_value("80 °C", "US"), "176.0 °F")
        self.assertEqual(garage_value("100 psi", "Metric"), "689.5 kPa")
        self.assertEqual(garage_value("1 in", "Metric"), "25.4 mm")

    def test_ambiguous_values_preserved(self):
        for value in ("57.2%", "1 step softer", "4", "3:1", "—", "3 clicks", "-3.2°"):
            self.assertEqual(garage_value(value, "US"), value)
            self.assertEqual(garage_value(value, "Metric"), value)

    def test_summary_speed_converted_without_changing_lap_timing(self):
        s = "Latest avg / max speed: 120.0 / 200.0 km/h\nBest: 1:24.522"
        us = unitized_lap_summary(s, "US")
        self.assertIn("74.6 / 124.3 mph", us)
        self.assertIn("1:24.522", us)
        self.assertEqual(unitized_lap_summary(s, "Metric"), s)


if __name__ == "__main__":
    unittest.main()
