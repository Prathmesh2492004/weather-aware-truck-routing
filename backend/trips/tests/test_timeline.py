from django.test import SimpleTestCase

from trips.services.eta import build_timeline
from trips.services.planner import checkpoint_miles, coverage


def straight_road(miles, mph, step=1.0):
    cum = [i * step for i in range(int(miles / step) + 1)]
    seconds = [step / mph * 3600] * (len(cum) - 1)
    return cum, seconds


class TimelineTest(SimpleTestCase):
    def test_speed_cap_slows_fast_segments(self):
        cum, secs = straight_road(130, mph=80)
        t = build_timeline(cum, secs, max_mph=65, include_breaks=False)
        self.assertAlmostEqual(t.total_hours, 2.0, places=3)

    def test_slower_segments_keep_their_own_time(self):
        cum, secs = straight_road(100, mph=50)
        t = build_timeline(cum, secs, max_mph=65, include_breaks=False)
        self.assertAlmostEqual(t.total_hours, 2.0, places=3)

    def test_hours_of_service_breaks(self):
        # 12 hours of driving at 50 mph
        cum, secs = straight_road(600, mph=50)
        t = build_timeline(cum, secs, max_mph=65)
        self.assertEqual([s["type"] for s in t.stops], ["break", "rest"])
        self.assertAlmostEqual(t.stops[0]["mile"], 400, delta=1)
        self.assertAlmostEqual(t.stops[1]["mile"], 550, delta=1)
        self.assertAlmostEqual(t.drive_hours, 12, places=3)
        self.assertAlmostEqual(t.total_hours, 12 + 0.5 + 10, places=2)

    def test_eta_after_a_break_includes_it(self):
        cum, secs = straight_road(600, mph=50)
        t = build_timeline(cum, secs, max_mph=65)
        self.assertAlmostEqual(t.hours_at_mile(300), 6, places=3)
        self.assertAlmostEqual(t.hours_at_mile(450), 9.5, places=3)

    def test_no_break_needed_right_at_the_destination(self):
        cum, secs = straight_road(400, mph=50)
        t = build_timeline(cum, secs, max_mph=65)
        self.assertEqual(t.stops, [])


class CheckpointTest(SimpleTestCase):
    def test_marks_include_start_and_destination(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])

    def test_no_duplicate_mark_when_distance_is_a_multiple(self):
        self.assertEqual(checkpoint_miles(50, 25), [0, 25, 50])

    def test_coverage_adds_up_to_route_length(self):
        marks = checkpoint_miles(137.4, 10)
        self.assertAlmostEqual(sum(coverage(marks)), 137.4)
