from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .serializers import HeatmapSerializer, PlanSerializer
from .services import ProviderError, geocoding, heatmap as heatmap_service
from .services.planner import HEATMAP_HOURS, plan_trip


def exception_handler(error, context):
    """Every failure reaches the client as {"detail": "a sentence to show the user"}."""
    if isinstance(error, ProviderError):
        return Response({"detail": str(error)}, status=502)
    response = drf_exception_handler(error, context)
    if response is not None and not (isinstance(response.data, dict) and "detail" in response.data):
        response.data = {"detail": _first_message(response.data), "fields": response.data}
    return response


def _first_message(errors, field=""):
    while isinstance(errors, (dict, list)) and errors:
        if isinstance(errors, dict):
            key = next(iter(errors))
            field, errors = ("" if key == "non_field_errors" else str(key)), errors[key]
        else:
            errors = errors[0]
    return f"{field.replace('_', ' ').capitalize()}: {errors}" if field else str(errors)


@api_view(["GET"])
def health(_request):
    return Response({"status": "ok"})


@api_view(["GET"])
def providers(_request):
    """Reach each free provider once with a tiny request, so a deploy can be checked end to end."""
    from django.conf import settings
    from .services.http import session

    probes = {
        "valhalla": lambda: session.post(f"{settings.VALHALLA_URL}/route", timeout=15, json={
            "locations": [{"lat": 41.88, "lon": -87.63}, {"lat": 41.9, "lon": -87.65}], "costing": "truck"}),
        "osrm": lambda: session.get(f"{settings.OSRM_URL}/route/v1/driving/-87.63,41.88;-87.65,41.9", timeout=15),
        "open_meteo": lambda: session.get(settings.OPEN_METEO_URL, timeout=15, params={
            "latitude": 41.88, "longitude": -87.63, "hourly": "wind_speed_10m", "forecast_days": 1}),
    }
    report = {}
    for name, probe in probes.items():
        try:
            response = probe()
            report[name] = {"status": response.status_code, "body": response.text[:160] if not response.ok else "ok",
                            "seconds": round(response.elapsed.total_seconds(), 2)}
        except Exception as error:  # noqa: BLE001 - report any failure as text
            report[name] = {"error": type(error).__name__, "detail": str(error)[:160]}
    return Response(report)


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
