from django.test import SimpleTestCase

from trips.services.risk import Risk, apply_load_rules, assess, rain_level, snow_level, wind_level


class WindBandsTest(SimpleTestCase):
    def test_band_edges(self):
        cases = [
            (0, Risk.LOW), (24.9, Risk.LOW),
            (25, Risk.MODERATE), (34.9, Risk.MODERATE),
            (35, Risk.HIGH), (44.9, Risk.HIGH),
            (45, Risk.SEVERE), (54.9, Risk.SEVERE),
            (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(wind_level(mph), expected)


class RainBandsTest(SimpleTestCase):
    def test_band_edges(self):
        cases = [
            (0.0, Risk.LOW), (0.09, Risk.LOW),
            (0.10, Risk.MODERATE), (0.24, Risk.MODERATE),
            (0.25, Risk.HIGH), (0.49, Risk.HIGH),
            (0.50, Risk.SEVERE), (1.00, Risk.SEVERE),
            (1.01, Risk.NO_TRAVEL),
        ]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(rain_level(rate), expected)


class SnowBandsTest(SimpleTestCase):
    def test_band_edges(self):
        cases = [
            (0.0, Risk.LOW), (0.49, Risk.LOW),
            (0.5, Risk.MODERATE), (0.99, Risk.MODERATE),
            (1.0, Risk.HIGH), (1.99, Risk.HIGH),
            (2.0, Risk.SEVERE), (3.0, Risk.SEVERE),
            (3.1, Risk.NO_TRAVEL),
        ]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(snow_level(rate), expected)


class LoadRulesTest(SimpleTestCase):
    def check(self, mph, load, expected):
        self.assertEqual(apply_load_rules(mph, load, wind_level(mph)), expected)

    def test_55_mph_stops_any_load(self):
        self.check(55, 0, Risk.NO_TRAVEL)

    def test_45_to_54_with_heavy_load_is_no_travel(self):
        self.check(45, 30_001, Risk.NO_TRAVEL)
        self.check(54, 45_000, Risk.NO_TRAVEL)

    def test_45_to_54_at_exactly_30k_stays_severe(self):
        self.check(50, 30_000, Risk.SEVERE)

    def test_35_to_44_over_40k_is_severe(self):
        self.check(35, 40_001, Risk.SEVERE)
        self.check(44, 80_000, Risk.SEVERE)

    def test_35_to_44_at_40k_stays_high(self):
        self.check(40, 40_000, Risk.HIGH)

    def test_light_wind_ignores_load(self):
        self.check(30, 80_000, Risk.MODERATE)


class AssessTest(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(wind_mph=10, rain_in_hr=0.3, snow_in_hr=2.5, load_lb=10_000)
        self.assertEqual(result.level, Risk.SEVERE)
        self.assertEqual(result.reasons, ["snow 2.5 in/hr"])

    def test_reason_mentions_load_when_it_changed_the_level(self):
        result = assess(wind_mph=38, rain_in_hr=0, snow_in_hr=0, load_lb=42_000)
        self.assertEqual(result.level, Risk.SEVERE)
        self.assertIn("42,000 lb", result.reasons[0])

    def test_calm_weather_has_no_reasons(self):
        result = assess(5, 0, 0, 20_000)
        self.assertEqual(result.level, Risk.LOW)
        self.assertEqual(result.reasons, [])
