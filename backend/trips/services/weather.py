"""Hourly forecasts from Open-Meteo (free, no key, many locations per call).

Locations are snapped to a ~3 mile grid before fetching. The forecast models
behind Open-Meteo are 3-11 km anyway, and snapping lets the three routes
share lookups wherever they overlap.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timezone

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

SNAP_DEG = 0.05
BATCH_SIZE = 80
CACHE_SECONDS = 30 * 60
HOURLY_FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall", "weather_code")


class WeatherError(RuntimeError):
    pass


@dataclass
class Hour:
    wind_mph: float
    gust_mph: float
    rain_in: float
    snow_in: float
    code: int

    def effective_wind(self, basis):
        return max(self.wind_mph, self.gust_mph) if basis == "gust" else self.wind_mph


def snap(point):
    lat, lon = point
    return (round(round(lat / SNAP_DEG) * SNAP_DEG, 4), round(round(lon / SNAP_DEG) * SNAP_DEG, 4))


def floor_hour(dt):
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


class Forecast:
    """Hourly series for a set of snapped locations over a fixed UTC window."""

    def __init__(self, start, series):
        self.start = start
        self._series = series  # {snapped point: [Hour, ...]}

    def at(self, point, when):
        hours = self._series.get(snap(point))
        if not hours:
            return None
        idx = round((when - self.start).total_seconds() / 3600)
        if 0 <= idx < len(hours):
            return hours[idx]
        return None

    def series(self, point):
        return self._series.get(snap(point)) or []


def fetch_forecast(points, start, end):
    """Hourly data for every point from `start` to `end` (UTC, inclusive)."""
    start, end = floor_hour(start), floor_hour(end)
    window = f"{start:%Y-%m-%dT%H:%M}/{end:%Y-%m-%dT%H:%M}"

    wanted = sorted({snap(p) for p in points})
    series, missing = {}, []
    for p in wanted:
        hit = cache.get(_cache_key(p, window))
        if hit is None:
            missing.append(p)
        else:
            series[p] = hit

    batches = [missing[i:i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch, result in zip(batches, pool.map(lambda b: _fetch_batch(b, start, end), batches)):
                for p, hours in zip(batch, result):
                    series[p] = hours
                    cache.set(_cache_key(p, window), hours, CACHE_SECONDS)

    return Forecast(start, series)


def _cache_key(p, window):
    return f"wx:{p[0]:.2f},{p[1]:.2f}:{window}"


def _fetch_batch(batch, start, end):
    params = {
        "latitude": ",".join(f"{lat:.3f}" for lat, _ in batch),
        "longitude": ",".join(f"{lon:.3f}" for _, lon in batch),
        "hourly": ",".join(HOURLY_FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_hour": f"{start:%Y-%m-%dT%H:%M}",
        "end_hour": f"{end:%Y-%m-%dT%H:%M}",
    }
    try:
        resp = requests.get(
            settings.OPEN_METEO_URL,
            params=params,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=30,
        )
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise WeatherError("The weather service is not responding, please try again.") from exc

    if resp.status_code != 200 or (isinstance(data, dict) and data.get("error")):
        reason = data.get("reason") if isinstance(data, dict) else None
        log.warning("open-meteo error %s: %s", resp.status_code, reason)
        raise WeatherError(reason or "Weather data is unavailable right now.")

    locations = data if isinstance(data, list) else [data]
    return [_to_hours(loc["hourly"]) for loc in locations]


def _to_hours(hourly):
    def col(name):
        return [v if v is not None else 0 for v in hourly.get(name, [])]

    wind, gust = col("wind_speed_10m"), col("wind_gusts_10m")
    rain, showers = col("rain"), col("showers")
    snow, code = col("snowfall"), col("weather_code")
    return [
        Hour(wind_mph=wind[i], gust_mph=gust[i], rain_in=rain[i] + showers[i], snow_in=snow[i], code=int(code[i]))
        for i in range(len(hourly.get("time", [])))
    ]
