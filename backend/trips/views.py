from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .serializers import HeatmapSerializer, PlanSerializer
from .services import ProviderError, geocoding
from .services import heatmap as heatmap_service
from .services import providers as provider_check
from .services.planner import HEATMAP_HOURS, plan_trip


def exception_handler(error, context):
    """Every failure reaches the client as {"detail": "a sentence to show the user"}."""
    if isinstance(error, ProviderError):
        return Response({"detail": str(error), "code": error.code}, status=502)
    response = drf_exception_handler(error, context)
    if response is not None and not (isinstance(response.data, dict) and "detail" in response.data):
        response.data = {"detail": _first_message(response.data), "code": "input", "fields": response.data}
    return response


FIELD_LABELS = {"load_lb": "Load weight", "interval": "Checkpoint spacing"}


def _first_message(errors, field=""):
    while isinstance(errors, (dict, list)) and errors:
        if isinstance(errors, dict):
            key = next(iter(errors))
            field, errors = ("" if key == "non_field_errors" else str(key)), errors[key]
        else:
            errors = errors[0]
    label = FIELD_LABELS.get(field, field.replace("_", " ").capitalize())
    return f"{label}: {errors}" if field and not str(errors).startswith(label) else str(errors)


@api_view(["GET"])
def health(_request):
    # The revision lets anyone check from the public URL which commit is actually deployed.
    return Response({"status": "ok", "revision": settings.REVISION})


@api_view(["GET"])
def providers(_request):
    return Response(provider_check.check())


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()[:100]
    return Response(geocoding.search(query) if len(query) >= 2 else [])


@api_view(["POST"])
def plan(request):
    form = PlanSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    return Response(
        plan_trip(data["origin"], data["destination"], data["departure"], data["load_lb"], int(data["interval"]))
    )


@api_view(["POST"])
def heatmap(request):
    form = HeatmapSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    return Response(heatmap_service.build(data["corridor"], data["departure_utc"], data["load_lb"], HEATMAP_HOURS))
