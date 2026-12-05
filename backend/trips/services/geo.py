"""Small geometry helpers. Points are (lat, lon) tuples in degrees."""
import math
from bisect import bisect_right

EARTH_RADIUS_MI = 3958.8
METERS_PER_MILE = 1609.344


def haversine_miles(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(coords):
    out = [0.0]
    for prev, cur in zip(coords, coords[1:]):
        out.append(out[-1] + haversine_miles(prev, cur))
    return out


def interpolate_along(coords, cum, mile):
    """Point at `mile` along the polyline (clamped to its ends)."""
    if mile <= 0:
        return coords[0]
    if mile >= cum[-1]:
        return coords[-1]
    i = bisect_right(cum, mile) - 1
    seg = cum[i + 1] - cum[i]
    t = 0.0 if seg == 0 else (mile - cum[i]) / seg
    (lat1, lon1), (lat2, lon2) = coords[i], coords[i + 1]
    return (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)


def destination_point(origin, bearing_deg, miles):
    lat1, lon1 = map(math.radians, origin)
    brg = math.radians(bearing_deg)
    d = miles / EARTH_RADIUS_MI
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


def initial_bearing(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


class LocalProjection:
    """Equirectangular projection to miles around a reference latitude.

    Good enough for "how far is this point from that line" questions at the
    scale of a road trip, and far cheaper than haversine in inner loops.
    """

    def __init__(self, ref_lat):
        self.kx = 69.172 * math.cos(math.radians(ref_lat))
        self.ky = 69.0

    def xy(self, p):
        return (p[1] * self.kx, p[0] * self.ky)


def _point_segment_dist(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    seg_len2 = dx * dx + dy * dy
    if seg_len2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def distance_to_polyline(point_xy, line_xy):
    return min(_point_segment_dist(point_xy, a, b) for a, b in zip(line_xy, line_xy[1:]))


def resample(coords, cum, count):
    """`count` points spread evenly by distance along the polyline."""
    if count < 2 or cum[-1] == 0:
        return [coords[0], coords[-1]]
    step = cum[-1] / (count - 1)
    return [interpolate_along(coords, cum, i * step) for i in range(count)]


def simplify(coords, tolerance_miles, keep=()):
    """Douglas-Peucker, iterative. Returns the indices of kept vertices.

    `keep` is a set of indices that must survive (e.g. rest stops).
    """
    n = len(coords)
    if n <= 2:
        return list(range(n))
    lats = [c[0] for c in coords]
    proj = LocalProjection((min(lats) + max(lats)) / 2)
    pts = [proj.xy(c) for c in coords]
    marked = bytearray(n)
    marked[0] = marked[-1] = 1
    for k in keep:
        marked[k] = 1

    anchors = [i for i in range(n) if marked[i]]
    stack = list(zip(anchors, anchors[1:]))
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        a, b = pts[start], pts[end]
        best_i, best_d = -1, tolerance_miles
        for i in range(start + 1, end):
            d = _point_segment_dist(pts[i], a, b)
            if d > best_d:
                best_i, best_d = i, d
        if best_i != -1:
            marked[best_i] = 1
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [i for i in range(n) if marked[i]]
