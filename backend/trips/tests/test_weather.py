from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from trips.services.weather import Forecast, Hour, choose_step, snap


class SnapTest(SimpleTestCase):
    def test_nearby_points_share_a_cell(self):
        self.assertEqual(snap((41.861, -87.629), 0.05), snap((41.869, -87.641), 0.05))

    def test_grid_coarsens_to_fit_the_budget(self):
        line = [(40.0, -100 + i * 0.02) for i in range(500)]  # ~520 miles of dense points
        self.assertEqual(choose_step(line, 1000), 0.05)
        step = choose_step(line, 60)
        self.assertGreater(step, 0.05)
        self.assertLessEqual(len({snap(p, step) for p in line}), 60)


class ForecastLookupTest(SimpleTestCase):
    def test_picks_the_nearest_hour(self):
        start = datetime(2026, 1, 1, 6, tzinfo=timezone.utc)
        hours = [Hour(wind_mph=h, gust_mph=h, rain_in=0, snow_in=0, code=0) for h in range(5)]
        fc = Forecast(start, 0.05, {snap((40, -100), 0.05): hours})
        self.assertEqual(fc.at((40.01, -100.01), start + timedelta(hours=2, minutes=20)).wind_mph, 2)
        self.assertEqual(fc.at((40, -100), start + timedelta(hours=2, minutes=40)).wind_mph, 3)
        self.assertIsNone(fc.at((40, -100), start + timedelta(hours=9)))
        self.assertIsNone(fc.at((45, -90), start))
