"""Place search through Photon (OpenStreetMap data, free, made for type-ahead)."""
import hashlib
import re

import requests
from django.conf import settings
from django.core.cache import cache

LATLON_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
# Nudges results towards North America without excluding anywhere else.
BIAS = {"lat": 39.8, "lon": -98.6}


class GeocodingError(RuntimeError):
    pass


def parse_latlon(text):
    m = LATLON_RE.match(text or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return {"label": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}
    return None


def search(query, limit=5):
    query = (query or "").strip()
    if len(query) < 2:
        return []
    point = parse_latlon(query)
    if point:
        return [point]

    key = "geo:%s:%d" % (hashlib.sha1(query.lower().encode()).hexdigest(), limit)
    cached = cache.get(key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            settings.PHOTON_URL,
            params={"q": query, "limit": limit * 2, "lang": "en", **BIAS},
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=10,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError) as exc:
        raise GeocodingError("Place search is unavailable right now.") from exc

    results, seen = [], set()
    for f in features:
        label = _label(f["properties"])
        if not label or label in seen:
            continue
        seen.add(label)
        lon, lat = f["geometry"]["coordinates"]
        results.append({"label": label, "lat": lat, "lon": lon})
        if len(results) == limit:
            break

    cache.set(key, results, 24 * 60 * 60)
    return results


def resolve(query):
    found = search(query, limit=1)
    if not found:
        raise GeocodingError(f"Couldn't find a place called '{query}'.")
    return found[0]


def _label(props):
    name = props.get("name") or props.get("street")
    if props.get("housenumber") and props.get("street"):
        name = f"{props['housenumber']} {props['street']}"
    parts = [name, props.get("city"), props.get("state")]
    if props.get("countrycode") and props["countrycode"].upper() != "US":
        parts.append(props.get("country"))
    out = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return ", ".join(out)
