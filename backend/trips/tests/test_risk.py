from django.test import SimpleTestCase

from trips.risk import RAIN_BANDS, Risk, assess, rain_risk, round_reading, severity, snow_risk, wind_risk


class WindRiskTests(SimpleTestCase):
    def test_bands_for_a_light_load(self):
        cases = {0: 0, 24.9: 0, 25: 1, 34.9: 1, 35: 2, 44.9: 2, 45: 3, 54.9: 3, 55: 4, 80: 4}
        for mph, expected in cases.items():
            self.assertEqual(wind_risk(mph, 10_000), expected, f"{mph} mph")

    def test_55_mph_is_no_travel_even_when_empty(self):
        self.assertEqual(wind_risk(55, 0), Risk.NO_TRAVEL)

    def test_severe_wind_is_no_travel_only_above_30000_lb(self):
        self.assertEqual(wind_risk(50, 30_000), Risk.SEVERE)
        self.assertEqual(wind_risk(50, 30_001), Risk.NO_TRAVEL)

    def test_high_wind_is_severe_only_above_40000_lb(self):
        self.assertEqual(wind_risk(40, 40_000), Risk.HIGH)
        self.assertEqual(wind_risk(40, 40_001), Risk.SEVERE)


class RoundingTests(SimpleTestCase):
    def test_level_matches_the_number_shown(self):
        wind, rain, _ = round_reading(34.6, 0.098, 0)
        self.assertEqual((wind, rain), (35, 0.1))
        self.assertEqual((wind_risk(wind, 0), rain_risk(rain)), (Risk.HIGH, Risk.MODERATE))


class PrecipitationRiskTests(SimpleTestCase):
    def test_rain_bands(self):
        for inches, expected in {0: 0, 0.09: 0, 0.10: 1, 0.25: 2, 0.50: 3, 1.00: 3, 1.01: 4}.items():
            self.assertEqual(rain_risk(inches), expected, f"{inches} in/hr")

    def test_snow_bands(self):
        for inches, expected in {0: 0, 0.49: 0, 0.5: 1, 1.0: 2, 2.0: 3, 3.0: 3, 3.1: 4}.items():
            self.assertEqual(snow_risk(inches), expected, f"{inches} in/hr")


class AssessmentTests(SimpleTestCase):
    def test_overall_is_the_worst_condition(self):
        self.assertEqual(assess(10, 0.3, 0.6, 0).overall, Risk.HIGH)

    def test_reports_when_the_load_raised_the_level(self):
        self.assertTrue(assess(40, 0, 0, 45_000).load_adjusted)
        self.assertFalse(assess(40, 0, 0, 20_000).load_adjusted)

    def test_severity_agrees_with_the_level(self):
        for inches in (0, 0.05, 0.1, 0.3, 0.7, 1.0, 5):
            level = rain_risk(inches)
            self.assertEqual(int(severity(inches, RAIN_BANDS, level)), level)
