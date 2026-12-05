from django.test import SimpleTestCase

from trips.services.recommend import explain, rank, score_route
from trips.services.risk import Risk


def route(levels, hours, span=10):
    return score_route([{"level": lvl, "covers_miles": span} for lvl in levels], hours)


L, M, H, S, N = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


class ScoreTest(SimpleTestCase):
    def test_miles_and_average(self):
        s = route([L, M, H, S], hours=5)
        self.assertEqual(s.severe_miles, 10)
        self.assertEqual(s.high_miles, 10)
        self.assertAlmostEqual(s.average_risk, 1.5)
        self.assertEqual(s.worst, S)

    def test_unknown_checkpoints_are_left_out_of_the_average(self):
        s = score_route([{"level": H, "covers_miles": 10}, {"level": None, "covers_miles": 30}], 1)
        self.assertEqual(s.unknown_miles, 30)
        self.assertEqual(s.average_risk, 2)


class RankTest(SimpleTestCase):
    def test_fewest_severe_beats_faster(self):
        fast = route([S, L, L], hours=10)
        slow = route([H, H, H], hours=14)
        self.assertEqual(rank([fast, slow]), [1, 0])

    def test_then_fewest_high(self):
        a = route([H, H, L], hours=10)
        b = route([H, M, M], hours=12)
        self.assertEqual(rank([a, b]), [1, 0])

    def test_then_average_risk(self):
        a = route([M, M, L], hours=10)
        b = route([M, L, L], hours=12)
        self.assertEqual(rank([a, b]), [1, 0])

    def test_then_travel_time(self):
        a = route([L, L], hours=12)
        b = route([L, L], hours=11)
        self.assertEqual(rank([a, b]), [1, 0])

    def test_no_travel_is_always_last(self):
        blocked = route([N, L, L, L], hours=8)
        stormy = route([S, S, S, S], hours=20)
        self.assertEqual(rank([blocked, stormy]), [1, 0])

    def test_explanation_names_the_deciding_rule(self):
        a = route([H, L], hours=10)
        b = route([S, L], hours=9)
        self.assertIn("Fewest Severe miles", explain(a, b, ["Route A", "Route B"]))
        c = route([L, L], hours=9)
        d = route([L, L], hours=10)
        self.assertIn("faster", explain(c, d, ["Route A", "Route B"]))
