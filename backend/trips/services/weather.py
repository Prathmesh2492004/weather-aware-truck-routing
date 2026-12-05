"""Hourly forecasts from Open-Meteo (free, no key, many locations per call).

Locations are snapped to a grid before fetching, so the three routes share
lookups wherever they overlap. The grid starts at ~3 miles (close to the
forecast models' own resolution) and is coarsened for long trips so a single
request stays inside Open-Meteo's free limit of 600 locations per minute.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timezone

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

SNAP_STEPS_DEG = (0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.5)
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


def snap(point, step):
    lat, lon = point
    return (round(round(lat / step) * step, 4), round(round(lon / step) * step, 4))


def choose_step(points, max_locations):
    for step in SNAP_STEPS_DEG:
        if len({snap(p, step) for p in points}) <= max_locations:
            return step
    return SNAP_STEPS_DEG[-1]


def floor_hour(dt):
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


class Forecast:
    """Hourly series for a set of snapped locations over a fixed UTC window."""

    def __init__(self, start, step, series):
        self.start = start
        self.step = step
        self._series = series  # {snapped point: [Hour, ...]}

    @property
    def grid_miles(self):
        return round(self.step * 69)

    def at(self, point, when):
        hours = self._series.get(snap(point, self.step))
        if not hours:
            return None
        idx = round((when - self.start).total_seconds() / 3600)
        if 0 <= idx < len(hours):
            return hours[idx]
        return None

    def series(self, point):
        return self._series.get(snap(point, self.step)) or []


def fetch_forecast(points, start, end, max_locations=250):
    """Hourly data for every point from `start` to `end` (UTC, inclusive)."""
    start, end = floor_hour(start), floor_hour(end)
    window = f"{start:%Y-%m-%dT%H:%M}/{end:%Y-%m-%dT%H:%M}"

    step = choose_step(points, max_locations)
    wanted = sorted({snap(p, step) for p in points})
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

    return Forecast(start, step, series)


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
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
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
        if resp.status_code == 429:
            raise WeatherError("The free weather API is rate limited right now. Please try again in a minute.")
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
