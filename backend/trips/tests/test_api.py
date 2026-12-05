"""End-to-end through the views with OSRM and Open-Meteo faked out."""
from datetime import datetime, timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

ORIGIN = {"label": "West", "lat": 40.0, "lon": -100.0}
DESTINATION = {"label": "East", "lat": 40.0, "lon": -98.0}


def _arc(bulge):
    pts = []
    for i in range(101):
        t = i / 100
        lat = 40.0 + bulge * 4 * t * (1 - t)
        pts.append([-100.0 + 2 * t, lat])
    return pts


def _osrm_route(coords):
    n = len(coords) - 1
    return {
        "distance": n * 1000.0,
        "duration": n * 60.0,
        "geometry": {"coordinates": coords},
        "legs": [{"annotation": {"duration": [60.0] * n}, "summary": "I 80"}],
    }


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


def fake_get(url, params=None, **kwargs):
    if "router" in url or "/route/v1/" in url:
        if url.count(";") == 1:
            return FakeResponse({"code": "Ok", "routes": [_osrm_route(_arc(0)), _osrm_route(_arc(0.4))]})
        return FakeResponse({"code": "Ok", "routes": [_osrm_route(_arc(-0.4))]})

    # Open-Meteo: strong wind north of 40.15N, calm elsewhere
    lats = [float(v) for v in params["latitude"].split(",")]
    start = datetime.fromisoformat(params["start_hour"])
    end = datetime.fromisoformat(params["end_hour"])
    hours = int((end - start).total_seconds() // 3600) + 1
    out = []
    for lat in lats:
        wind = 38.0 if lat > 40.15 else 5.0
        out.append({
            "hourly": {
                "time": [(start + timedelta(hours=h)).isoformat() for h in range(hours)],
                "wind_speed_10m": [wind] * hours,
                "wind_gusts_10m": [wind] * hours,
                "rain": [0.0] * hours,
                "showers": [0.0] * hours,
                "snowfall": [0.0] * hours,
                "weather_code": [3] * hours,
            }
        })
    return FakeResponse(out if len(out) > 1 else out[0])


@mock.patch("trips.services.weather.requests.get", side_effect=fake_get)
@mock.patch("trips.services.routing.requests.get", side_effect=fake_get)
class PlanApiTest(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.departure = (timezone.now() + timedelta(hours=1)).isoformat()

    def post(self, url, body):
        return self.client.post(url, body, content_type="application/json")

    def test_plan_returns_three_ranked_routes(self, *_):
        res = self.post("/api/trips/plan/", {
            "origin": ORIGIN, "destination": DESTINATION,
            "departure": self.departure, "load_lb": 42_000, "interval_miles": 10,
        })
        self.assertEqual(res.status_code, 200, res.content)
        data = res.json()
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual([r["rank"] for r in data["routes"]], [1, 2, 3])

        # the northern arc runs through 38 mph wind with a 42k lb load -> Severe
        worst = data["routes"][-1]
        self.assertEqual(worst["score"]["worst"], "severe")
        self.assertGreater(worst["score"]["severe_miles"], 0)
        self.assertEqual(data["routes"][0]["score"]["severe_miles"], 0)
        self.assertEqual(data["recommended"], data["routes"][0]["id"])

        cps = data["routes"][0]["checkpoints"]
        self.assertEqual(cps[0]["mile"], 0)
        self.assertEqual(cps[1]["mile"], 10)
        self.assertTrue(all(cp["level"] for cp in cps))

    def test_lighter_load_is_only_high(self, *_):
        res = self.post("/api/trips/plan/", {
            "origin": ORIGIN, "destination": DESTINATION,
            "departure": self.departure, "load_lb": 20_000, "interval_miles": 25,
        })
        worst = res.json()["routes"][-1]
        self.assertEqual(worst["score"]["worst"], "high")

    def test_validation(self, *_):
        res = self.post("/api/trips/plan/", {
            "origin": ORIGIN, "destination": DESTINATION,
            "departure": (timezone.now() - timedelta(days=1)).isoformat(),
            "load_lb": -5, "interval_miles": 15,
        })
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.json()), {"departure", "load_lb", "interval_miles"})

    def test_heatmap(self, *_):
        res = self.post("/api/trips/heatmap/", {
            "paths": [[[40.0, -100.0], [40.0, -98.0]]],
            "departure": self.departure, "load_lb": 42_000,
        })
        self.assertEqual(res.status_code, 200, res.content)
        data = res.json()
        self.assertEqual(len(data["layers"]["risk"]), 49)
        self.assertEqual(len(data["layers"]["risk"][0]), len(data["cells"]))
        self.assertIn(3, data["layers"]["risk"][0])  # severe cells north of the line


class IndexTest(SimpleTestCase):
    def test_root_lists_the_endpoints(self):
        for url in ("/", "/api/"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            self.assertIn("plan", res.json()["endpoints"])
