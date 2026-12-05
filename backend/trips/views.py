import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import HeatmapRequestSerializer, PlanRequestSerializer
from .services import geocoding
from .services.heatmap import build_heatmap
from .services.planner import plan_trip
from .services.routing import RoutingError
from .services.weather import WeatherError

log = logging.getLogger(__name__)

UPSTREAM_ERRORS = (RoutingError, WeatherError, geocoding.GeocodingError)


@api_view(["GET"])
def index(request):
    base = request.build_absolute_uri("/api/")
    return Response({
        "name": "Weather-Aware Truck Routing API",
        "endpoints": {
            "health": {"method": "GET", "url": f"{base}health/"},
            "geocode": {"method": "GET", "url": f"{base}geocode/?q=denver"},
            "plan": {"method": "POST", "url": f"{base}trips/plan/"},
            "heatmap": {"method": "POST", "url": f"{base}trips/heatmap/"},
        },
        "docs": "https://github.com/Prathmesh2492004/weather-aware-truck-routing#api",
    })


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["GET"])
def geocode(request):
    try:
        results = geocoding.search(request.query_params.get("q", ""))
    except geocoding.GeocodingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return Response({"results": results})


@api_view(["POST"])
def plan(request):
    form = PlanRequestSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data

    try:
        origin = _resolve(data["origin"])
        destination = _resolve(data["destination"])
        if (origin["lat"], origin["lon"]) == (destination["lat"], destination["lon"]):
            return Response({"detail": "Origin and destination are the same place."}, status=400)
        result = plan_trip(
            origin,
            destination,
            data["departure"],
            data["load_lb"],
            data["interval_miles"],
            rest_breaks=data["rest_breaks"],
        )
    except geocoding.GeocodingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except UPSTREAM_ERRORS as exc:
        log.warning("plan failed: %s", exc)
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(result)


@api_view(["POST"])
def heatmap(request):
    form = HeatmapRequestSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    try:
        result = build_heatmap(data["paths"], data["departure"], data["load_lb"])
    except WeatherError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(result)


def _resolve(place):
    if place["lat"] is not None:
        return place
    return geocoding.resolve(place["label"])
