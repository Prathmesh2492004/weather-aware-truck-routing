from django.test import SimpleTestCase

from trips.services import geo
from trips.services.heatmap import build_grid
from trips.services.routing import RouteOption, _remove_spur, shared_fraction


class GeoTest(SimpleTestCase):
    def test_haversine_one_degree_of_latitude(self):
        self.assertAlmostEqual(geo.haversine_miles((40, -100), (41, -100)), 69.1, delta=0.1)

    def test_interpolate_halfway(self):
        coords = [(40.0, -100.0), (41.0, -100.0)]
        lat, lon = geo.interpolate_along(coords, geo.cumulative_miles(coords), 34.55)
        self.assertAlmostEqual(lat, 40.5, places=2)

    def test_simplify_drops_collinear_points_but_keeps_requested_ones(self):
        coords = [(40.0, -100 + i * 0.01) for i in range(50)]
        kept = geo.simplify(coords, 0.01, keep={20})
        self.assertEqual(kept, [0, 20, 49])


class SpurTest(SimpleTestCase):
    def test_out_and_back_is_cut(self):
        a, b, c, d, e = (0, 0), (0, 0.01), (0, 0.02), (0.01, 0.02), (0.02, 0.02)
        coords = [a, b, c, b, d, e]
        seconds = [1, 2, 2, 3, 4]
        new_coords, new_seconds = _remove_spur(coords, seconds, 2)
        self.assertEqual(new_coords, [a, b, d, e])
        self.assertEqual(new_seconds, [1, 3, 4])
        self.assertEqual(len(new_seconds), len(new_coords) - 1)

    def test_no_spur_leaves_route_alone(self):
        coords = [(0, 0), (0, 0.01), (0, 0.02)]
        self.assertEqual(_remove_spur(coords, [1, 1], 1), (coords, [1, 1]))


class SharedFractionTest(SimpleTestCase):
    def option(self, coords):
        return RouteOption(coords=coords, segment_seconds=[1] * (len(coords) - 1), distance_miles=0, duration_hours=0)

    def test_same_route_is_fully_shared(self):
        r = self.option([(40, -100), (40, -99)])
        self.assertEqual(shared_fraction(r, r), 1.0)

    def test_parallel_route_far_away_shares_nothing(self):
        a = self.option([(40, -100), (40, -99)])
        b = self.option([(41, -100), (41, -99)])
        self.assertEqual(shared_fraction(a, b), 0.0)


class GridTest(SimpleTestCase):
    def test_cells_stay_near_the_route_and_under_the_limit(self):
        path = [(41.88, -87.63), (41.26, -95.94), (39.74, -104.99)]
        grid = build_grid([path], buffer_miles=40, max_cells=300)
        self.assertLessEqual(len(grid["cells"]), 300)
        self.assertGreater(len(grid["cells"]), 50)
        self.assertEqual(len(grid["cells"]), len(grid["fade"]))
        b = grid["bounds"]
        self.assertLess(b["west"], -104.99)
        self.assertGreater(b["east"], -87.63)
        for lat, lon in grid["centers"]:
            self.assertTrue(b["south"] < lat < b["north"])
