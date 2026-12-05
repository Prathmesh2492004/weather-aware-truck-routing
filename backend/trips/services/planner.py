"""Builds the full trip plan the frontend renders."""
from datetime import timedelta

from django.conf import settings

from . import geo
from .eta import build_timeline
from .recommend import explain, rank, score_route
from .risk import Risk, assess
from .routing import get_route_options
from .weather import fetch_forecast

FORECAST_HORIZON = timedelta(days=15)
PATH_TOLERANCE_MI = 0.03
ROUTE_IDS = "ABCDE"


def checkpoint_miles(total, interval):
    """0, interval, 2*interval, ... and the destination itself."""
    marks = []
    mile = 0.0
    while mile < total - 0.5:
        marks.append(mile)
        mile += interval
    marks.append(total)
    return marks


def coverage(marks):
    """Miles of road each checkpoint stands for: half the gap on each side."""
    out = []
    for i, m in enumerate(marks):
        prev_gap = m - marks[i - 1] if i > 0 else 0.0
        next_gap = marks[i + 1] - m if i < len(marks) - 1 else 0.0
        out.append((prev_gap + next_gap) / 2)
    return out


def plan_trip(origin, destination, departure, load_lb, interval_miles, rest_breaks=True, now=None):
    options = get_route_options((origin["lat"], origin["lon"]), (destination["lat"], destination["lon"]))

    prepared = []
    for option in options:
        cum = option.cum_miles()
        timeline = build_timeline(cum, option.segment_seconds, settings.TRUCK_MAX_MPH, rest_breaks)
        marks = checkpoint_miles(cum[-1], interval_miles)
        checkpoints = [
            {
                "mile": m,
                "point": geo.interpolate_along(option.coords, cum, m),
                "hours": timeline.hours_at_mile(m),
                "covers_miles": span,
            }
            for m, span in zip(marks, coverage(marks))
        ]
        prepared.append((option, cum, timeline, checkpoints))

    warnings = []
    latest = departure + timedelta(hours=max(t.total_hours for _, _, t, _ in prepared))
    horizon = (now or departure) + FORECAST_HORIZON
    all_points = [cp["point"] for *_, cps in prepared for cp in cps]
    forecast = fetch_forecast(all_points, departure, min(latest, horizon) + timedelta(hours=1))

    wind_basis = settings.WIND_BASIS
    for *_, checkpoints in prepared:
        for cp in checkpoints:
            when = departure + timedelta(hours=cp["hours"])
            hour = forecast.at(cp["point"], when) if when <= horizon else None
            cp["eta"] = when
            cp["weather"] = hour
            if hour is None:
                cp["level"], cp["reasons"] = None, []
                continue
            result = assess(hour.effective_wind(wind_basis), hour.rain_in, hour.snow_in, load_lb)
            cp["level"], cp["reasons"] = result.level, result.reasons

    scores = [score_route(cps, timeline.total_hours) for _, _, timeline, cps in prepared]
    order = rank(scores)

    # Letters follow travel time (A = fastest) so they stay stable when the weather changes.
    routes = []
    for idx, (option, cum, timeline, checkpoints) in enumerate(prepared):
        route_id = ROUTE_IDS[idx]
        routes.append(_route_payload(route_id, option, cum, timeline, checkpoints, scores[idx], departure))
        routes[-1]["rank"] = order.index(idx) + 1
        if scores[idx].unknown_miles > 0:
            warnings.append(
                f"Route {route_id}: {scores[idx].unknown_miles:.0f} mi are beyond the forecast range and were not rated."
            )

    best = order[0]
    runner = order[1] if len(order) > 1 else None
    reason = explain(
        scores[best],
        scores[runner] if runner is not None else None,
        [f"Route {ROUTE_IDS[best]}", f"Route {ROUTE_IDS[runner]}" if runner is not None else ""],
    )
    if len(options) < 3:
        warnings.append(f"Only {len(options)} distinct route(s) exist between these places.")
    if scores[best].no_travel_miles > 0:
        warnings.append("Every route currently has No Travel conditions on it.")

    return {
        "origin": origin,
        "destination": destination,
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "interval_miles": interval_miles,
        "rest_breaks": rest_breaks,
        "wind_basis": wind_basis,
        "weather_grid_miles": forecast.grid_miles,
        "recommended": ROUTE_IDS[best],
        "reason": reason,
        "routes": sorted(routes, key=lambda r: r["rank"]),
        "warnings": warnings,
    }


def _route_payload(route_id, option, cum, timeline, checkpoints, score, departure):
    stop_indices = {s["index"] for s in timeline.stops}
    path = []
    for i in geo.simplify(option.coords, PATH_TOLERANCE_MI, keep=stop_indices):
        lat, lon = option.coords[i]
        path.append([round(lat, 5), round(lon, 5), round(cum[i], 2), round(timeline.arrive[i], 3)])
        if i in stop_indices:
            path.append([round(lat, 5), round(lon, 5), round(cum[i], 2), round(timeline.depart[i], 3)])

    return {
        "id": route_id,
        "roads": option.roads,
        "source": option.source,
        "distance_miles": round(option.distance_miles, 1),
        "drive_hours": round(timeline.drive_hours, 2),
        "total_hours": round(timeline.total_hours, 2),
        "arrival": (departure + timedelta(hours=timeline.total_hours)).isoformat(),
        "score": {
            "miles_by_level": {lvl.slug: round(score.miles_by_level[lvl], 1) for lvl in Risk},
            "unknown_miles": round(score.unknown_miles, 1),
            "severe_miles": round(score.severe_miles, 1),
            "high_miles": round(score.high_miles, 1),
            "average_risk": round(score.average_risk, 3),
            "worst": score.worst.slug,
        },
        "stops": [
            {
                "type": s["type"],
                "mile": round(s["mile"], 1),
                "lat": option.coords[s["index"]][0],
                "lon": option.coords[s["index"]][1],
                "start": (departure + timedelta(hours=s["start_hours"])).isoformat(),
                "duration_hours": s["duration_hours"],
            }
            for s in timeline.stops
        ],
        "checkpoints": [_checkpoint_payload(i, cp) for i, cp in enumerate(checkpoints)],
        "path": path,
    }


def _checkpoint_payload(i, cp):
    wx = cp["weather"]
    lat, lon = cp["point"]
    return {
        "n": i,
        "mile": round(cp["mile"], 1),
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "eta": cp["eta"].isoformat(),
        "hours": round(cp["hours"], 2),
        "covers_miles": round(cp["covers_miles"], 2),
        "level": cp["level"].slug if cp["level"] is not None else None,
        "reasons": cp["reasons"],
        "wind_mph": round(wx.wind_mph, 1) if wx else None,
        "gust_mph": round(wx.gust_mph, 1) if wx else None,
        "rain_in_hr": round(wx.rain_in, 3) if wx else None,
        "snow_in_hr": round(wx.snow_in, 2) if wx else None,
        "weather_code": wx.code if wx else None,
    }
