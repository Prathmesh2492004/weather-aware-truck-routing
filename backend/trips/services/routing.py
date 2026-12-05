"""Route options from the public OSRM server.

OSRM usually returns one or two alternatives. When it gives fewer than three,
extra candidates are made by forcing the route through a point offset to the
side of the straight line, and kept only if they are genuinely different.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import requests
from django.conf import settings
from django.core.cache import cache

from . import geo

log = logging.getLogger(__name__)

MAX_DETOUR_RATIO = 1.45      # a candidate can't be more than 45% longer than the fastest
MAX_SHARED_FRACTION = 0.8    # ...and must leave the existing routes for at least 20% of its length
SPUR_TOLERANCE_MI = 0.03


class RoutingError(RuntimeError):
    pass


@dataclass
class RouteOption:
    coords: list               # [(lat, lon), ...]
    segment_seconds: list      # len(coords) - 1
    distance_miles: float
    duration_hours: float
    roads: list = field(default_factory=list)
    source: str = "osrm"

    def cum_miles(self):
        return geo.cumulative_miles(self.coords)


def get_route_options(origin, destination, wanted=3):
    key = "routes:%.4f,%.4f:%.4f,%.4f:%d" % (*origin, *destination, wanted)
    cached = cache.get(key)
    if cached:
        return cached

    options = _request([origin, destination], alternatives=wanted)
    if not options:
        raise RoutingError("No drivable route was found between these places.")

    # Left and right detours are requested together; the wider pair only if still short.
    for pair in _via_candidates(origin, destination):
        if len(options) >= wanted:
            break
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda via: _try_via(origin, via, destination), pair))
        for found in results:
            if found and len(options) < wanted and _is_distinct(found, options):
                options.append(found)

    options.sort(key=lambda r: r.duration_hours)
    cache.set(key, options, 60 * 60)
    return options


def _via_candidates(origin, destination):
    """Pairs of points to the left and right of the straight line, nearer pair first."""
    straight = geo.haversine_miles(origin, destination)
    bearing = geo.initial_bearing(origin, destination)
    mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    for fraction in (0.15, 0.28):
        offset = min(max(straight * fraction, 8), 220)
        yield [geo.destination_point(mid, bearing + side, offset) for side in (90, -90)]


def _try_via(origin, via, destination):
    try:
        found = _request([origin, via, destination], alternatives=0)
    except RoutingError as exc:
        log.info("via route failed: %s", exc)
        return None
    if not found:
        return None
    found[0].source = "osrm-via"
    return found[0]


def _is_distinct(candidate, existing):
    fastest = min(r.distance_miles for r in existing)
    if candidate.distance_miles > fastest * MAX_DETOUR_RATIO:
        return False
    return all(shared_fraction(candidate, other) < MAX_SHARED_FRACTION for other in existing)


def shared_fraction(a, b, samples=80, within_miles=1.0):
    """Share of route `a` that runs along route `b`."""
    proj = geo.LocalProjection((a.coords[0][0] + a.coords[-1][0]) / 2)
    b_cum = b.cum_miles()
    b_line = [proj.xy(p) for p in geo.resample(b.coords, b_cum, min(600, max(50, int(b_cum[-1]))))]
    a_pts = geo.resample(a.coords, a.cum_miles(), samples)
    hits = sum(1 for p in a_pts if geo.distance_to_polyline(proj.xy(p), b_line) <= within_miles)
    return hits / len(a_pts)


def _request(points, alternatives):
    coords = ";".join("%.6f,%.6f" % (lon, lat) for lat, lon in points)
    params = {
        "overview": "full",
        "geometries": "geojson",
        "annotations": "duration",
        "steps": "true",  # needed for the road names in leg summaries
        "alternatives": str(alternatives) if alternatives else "false",
    }
    if len(points) > 2:
        # Allow a U-turn at the via point so any dead-end spur is an exact
        # out-and-back that _remove_spurs can cut off.
        params["continue_straight"] = "false"
    try:
        resp = requests.get(
            f"{settings.OSRM_URL}/route/v1/driving/{coords}",
            params=params,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=25,
        )
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise RoutingError("The routing service is not responding, please try again.") from exc

    if data.get("code") != "Ok":
        if data.get("code") in ("NoRoute", "NoSegment"):
            return []
        raise RoutingError(data.get("message") or "Routing failed.")
    return [_parse(route) for route in data.get("routes", [])]


def _parse(route):
    coords = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
    seconds = []
    junctions = []
    for leg in route["legs"]:
        seconds.extend(leg["annotation"]["duration"])
        junctions.append(len(seconds))
    junctions.pop()  # the last one is the destination

    if len(seconds) != len(coords) - 1:
        # Shouldn't happen, but fall back to spreading time evenly by distance.
        cum = geo.cumulative_miles(coords)
        total = route["duration"]
        seconds = [(cum[i + 1] - cum[i]) / cum[-1] * total if cum[-1] else 0 for i in range(len(coords) - 1)]
        junctions = []

    for j in reversed(junctions):
        coords, seconds = _remove_spur(coords, seconds, j)

    distance = geo.cumulative_miles(coords)[-1]
    return RouteOption(
        coords=coords,
        segment_seconds=seconds,
        distance_miles=distance,
        duration_hours=sum(seconds) / 3600.0,
        roads=_road_names(route),
    )


def _remove_spur(coords, seconds, j):
    """Cut an out-and-back detour around vertex j (where a via leg ends)."""
    k = 1
    while (
        j - k >= 0
        and j + k < len(coords)
        and geo.haversine_miles(coords[j - k], coords[j + k]) < SPUR_TOLERANCE_MI
    ):
        k += 1
    if k == 1:
        return coords, seconds
    # coords[j-k+1] and coords[j+k-1] are the same place: drop everything between.
    lo, hi = j - k + 1, j + k - 1
    return coords[: lo + 1] + coords[hi + 1:], seconds[:lo] + seconds[hi:]


def _road_names(route):
    names = []
    for leg in route["legs"]:
        for part in (leg.get("summary") or "").split(","):
            part = part.strip()
            if part and part not in names:
                names.append(part)
    return names[:3]
