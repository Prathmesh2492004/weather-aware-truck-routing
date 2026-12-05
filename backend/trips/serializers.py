from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

MAX_DAYS_AHEAD = 7


class PlaceField(serializers.Field):
    """Accepts {"label", "lat", "lon"} from the autocomplete, or plain text."""

    default_error_messages = {"invalid": "Enter a place name or pick one from the list."}

    def to_internal_value(self, data):
        if isinstance(data, str):
            if not data.strip():
                self.fail("invalid")
            return {"label": data.strip(), "lat": None, "lon": None}
        if not isinstance(data, dict):
            self.fail("invalid")
        try:
            lat, lon = float(data["lat"]), float(data["lon"])
        except (KeyError, TypeError, ValueError):
            text = str(data.get("label") or "").strip()
            if not text:
                self.fail("invalid")
            return {"label": text, "lat": None, "lon": None}
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            self.fail("invalid")
        return {"label": str(data.get("label") or f"{lat:.4f}, {lon:.4f}"), "lat": lat, "lon": lon}

    def to_representation(self, value):
        return value


def validate_departure(value):
    now = timezone.now()
    if value < now - timedelta(hours=1):
        raise serializers.ValidationError("Departure can't be in the past.")
    if value > now + timedelta(days=MAX_DAYS_AHEAD):
        raise serializers.ValidationError(f"Departure must be within the next {MAX_DAYS_AHEAD} days (forecast range).")
    return value


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceField()
    destination = PlaceField()
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lb = serializers.FloatField(min_value=0, max_value=120_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)
    rest_breaks = serializers.BooleanField(default=True)


class HeatmapRequestSerializer(serializers.Serializer):
    paths = serializers.ListField(
        child=serializers.ListField(
            child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=4),
            min_length=2,
            max_length=600,
        ),
        min_length=1,
        max_length=5,
    )
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lb = serializers.FloatField(min_value=0, max_value=120_000)

    def validate_paths(self, paths):
        return [[(p[0], p[1]) for p in path] for path in paths]
