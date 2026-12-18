from datetime import UTC

from rest_framework import serializers

from .services.planner import forecast_window_ok

MAX_DEPARTURE_DAYS = 10  # forecasts run 16 days; this leaves room for the trip and the heatmap
MAX_LOAD_LB = 48_000  # close to the most a standard tractor-trailer can carry under 80,000 lb gross


LOAD_ERRORS = {
    "min_value": "Load weight can't be negative.",
    "max_value": f"Load weight can be at most {MAX_LOAD_LB:,} lb.",
    "invalid": "Load weight must be a whole number of pounds.",
}


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200)
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class LocalDateTimeField(serializers.Field):
    """A wall-clock time with no zone, e.g. 2026-12-15T08:00. It is read on the origin's clock."""

    def to_internal_value(self, value):
        from django.utils.dateparse import parse_datetime

        try:
            parsed = parse_datetime(str(value))
        except ValueError:
            parsed = None
        if parsed is None or parsed.tzinfo is not None:
            raise serializers.ValidationError("Enter a valid departure date and time.")
        return parsed

    def to_representation(self, value):
        return value.isoformat()


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = LocalDateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB, error_messages=LOAD_ERRORS)
    interval = serializers.ChoiceField(
        choices=[10, 25, 50], error_messages={"invalid_choice": "Checkpoint spacing must be 10, 25 or 50 miles."}
    )

    def validate(self, data):
        origin, destination = data["origin"], data["destination"]
        if abs(origin["lat"] - destination["lat"]) + abs(origin["lon"] - destination["lon"]) < 0.02:
            raise serializers.ValidationError("Origin and destination are the same place.")
        if not forecast_window_ok(data["departure"], origin["lat"], origin["lon"], MAX_DEPARTURE_DAYS):
            raise serializers.ValidationError(
                f"Choose a departure between now and {MAX_DEPARTURE_DAYS} days from now, in the origin's local time."
            )
        return data


class HeatmapSerializer(serializers.Serializer):
    corridor = serializers.ListField(
        child=serializers.ListField(
            child=serializers.FloatField(min_value=-180, max_value=180), min_length=2, max_length=2
        ),
        min_length=1,
        max_length=1500,
    )
    departure_utc = serializers.DateTimeField(default_timezone=UTC)
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB, error_messages=LOAD_ERRORS)
