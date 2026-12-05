"""Weather grid around the trip corridor for the 0-48 h forecast slider.

Cells are laid out evenly in Web Mercator so the frontend can stretch the
grid over the map as a single image without any re-projection. Only cells
within BUFFER_MILES of a route are kept; `fade` lets the edges blend out.
"""
import math
from datetime import timedelta

from django.conf import settings

from . import geo
from .risk import assess
from .weather import fetch_forecast, floor_hour

HOURS = 48
BUFFER_MILES = 40
MAX_CELLS = 220
MIN_SPACING_MI = 6


def _merc_y(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _lat_from_merc(y):
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)


def build_grid(paths, buffer_miles=BUFFER_MILES, max_cells=MAX_CELLS):
    lats = [p[0] for path in paths for p in path]
    lons = [p[1] for path in paths for p in path]
    mid_lat = (min(lats) + max(lats)) / 2
    proj = geo.LocalProjection(mid_lat)

    longest = max(geo.cumulative_miles(path)[-1] for path in paths)
    area = longest * 2 * buffer_miles * 1.4 + math.pi * buffer_miles ** 2
    spacing = max(MIN_SPACING_MI, math.sqrt(area / max_cells))

    for _ in range(6):
        grid = _grid(paths, proj, mid_lat, lats, lons, spacing, buffer_miles)
        if len(grid["cells"]) <= max_cells:
            return grid
        spacing *= math.sqrt(len(grid["cells"]) / max_cells) * 1.03
    return grid


def _grid(paths, proj, mid_lat, lats, lons, spacing, buffer_miles):
    # spacing in Mercator units (radians of longitude) at the corridor's middle latitude
    step = spacing / (geo.EARTH_RADIUS_MI * math.cos(math.radians(mid_lat)))
    pad_lat = (buffer_miles + spacing) / 69.0
    pad_lon = (buffer_miles + spacing) / (69.17 * math.cos(math.radians(mid_lat)))

    west = math.radians(min(lons) - pad_lon)
    east = math.radians(max(lons) + pad_lon)
    top = _merc_y(min(89.0, max(lats) + pad_lat))
    bottom = _merc_y(max(-89.0, min(lats) - pad_lat))
    cols = max(1, math.ceil((east - west) / step))
    rows = max(1, math.ceil((top - bottom) / step))

    # Route samples every ~third of a cell; nearest-sample distance is plenty accurate here.
    samples = []
    for path in paths:
        cum = geo.cumulative_miles(path)
        count = max(2, int(cum[-1] / (spacing / 3)) + 1)
        samples.extend(proj.xy(p) for p in geo.resample(path, cum, count))

    reach = buffer_miles + spacing * 0.5
    cells, centers, fade = [], [], []
    for r in range(rows):
        lat = _lat_from_merc(top - (r + 0.5) * step)
        for c in range(cols):
            lon = math.degrees(west + (c + 0.5) * step)
            x, y = proj.xy((lat, lon))
            d2 = min((x - sx) ** 2 + (y - sy) ** 2 for sx, sy in samples)
            d = math.sqrt(d2)
            if d > reach:
                continue
            cells.append(r * cols + c)
            centers.append((lat, lon))
            fade.append(round(min(1.0, (reach - d) / spacing), 2))

    return {
        "cols": cols,
        "rows": rows,
        "spacing_miles": round(spacing, 1),
        "bounds": {
            "north": _lat_from_merc(top),
            "south": _lat_from_merc(top - rows * step),
            "west": math.degrees(west),
            "east": math.degrees(west + cols * step),
        },
        "cells": cells,
        "centers": centers,
        "fade": fade,
    }


def build_heatmap(paths, departure, load_lb):
    grid = build_grid(paths)
    start = floor_hour(departure)
    forecast = fetch_forecast(grid["centers"], start, start + timedelta(hours=HOURS), max_locations=MAX_CELLS)
    basis = settings.WIND_BASIS

    layers = {"risk": [], "wind": [], "rain": [], "snow": []}
    for h in range(HOURS + 1):
        risk, wind, rain, snow = [], [], [], []
        for center in grid["centers"]:
            series = forecast.series(center)
            hour = series[h] if h < len(series) else None
            if hour is None:
                risk.append(None)
                wind.append(None)
                rain.append(None)
                snow.append(None)
                continue
            w = hour.effective_wind(basis)
            risk.append(int(assess(w, hour.rain_in, hour.snow_in, load_lb).level))
            wind.append(round(w, 1))
            rain.append(round(hour.rain_in, 3))
            snow.append(round(hour.snow_in, 2))
        layers["risk"].append(risk)
        layers["wind"].append(wind)
        layers["rain"].append(rain)
        layers["snow"].append(snow)

    grid.pop("centers")
    return {
        **grid,
        "start": start.isoformat(),
        "departure": departure.isoformat(),
        "hours": HOURS,
        "wind_basis": basis,
        "layers": layers,
    }
