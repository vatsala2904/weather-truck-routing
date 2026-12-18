"""Puts it together: routes -> checkpoints -> forecast at each ETA -> risk -> recommendation."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from tzfpy import get_tz

from ..recommend import recommend, summarise
from ..risk import assess, round_reading
from .geometry import simplify
from .routing import get_routes
from .weather import get_forecasts, sources

HEATMAP_HOURS = 48
CORRIDOR_STEP_MILES = 10


def local_zone(lat, lon):
    return ZoneInfo(get_tz(lon, lat) or "UTC")


def plan_trip(origin, destination, departure_local, load_lb, interval):
    """origin/destination: {label, lat, lon}. departure_local: naive time on the origin's clock."""
    start, end = (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])
    departure = departure_local.replace(tzinfo=local_zone(*start)).astimezone(UTC)
    routes, routing_note = get_routes(start, end, load_lb)

    marks = [[(mile, *route.path.at_mile(mile)) for mile in route.path.checkpoint_miles(interval)] for route in routes]
    latest = departure + timedelta(seconds=max(r.path.total_seconds for r in routes))
    all_forecasts = get_forecasts([point for route in marks for _, point, _ in route], departure, latest)
    forecasts = iter(all_forecasts)

    results = []
    for number, (route, route_marks) in enumerate(zip(routes, marks, strict=True), start=1):
        checkpoints = [
            _checkpoint(i, mile, point, departure + timedelta(seconds=seconds), next(forecasts), load_lb)
            for i, (mile, point, seconds) in enumerate(route_marks)
        ]
        summary = summarise(checkpoints, route.path.total_miles)
        summary.update(
            miles=round(route.path.total_miles, 1),
            duration_s=round(route.path.total_seconds),
            arrival=checkpoints[-1]["eta_local"],
        )
        results.append(
            {
                "id": number,
                "name": route.name,
                "summary": summary,
                "checkpoints": checkpoints,
                "geometry": [[round(lon, 5), round(lat, 5)] for lat, lon in simplify(route.path.points)],
            }
        )

    ordered, best, reason = recommend(results)
    for route in ordered:
        summary = route["summary"]
        summary["miles_by_level"] = {level.name: round(m, 1) for level, m in summary["miles_by_level"].items()}
        summary["average_risk"] = round(summary["average_risk"], 2)
    return {
        "origin": origin,
        "destination": destination,
        "departure_utc": departure.isoformat(),
        "departure_local": departure.astimezone(local_zone(*start)).isoformat(),
        "origin_timezone": str(local_zone(*start)),
        "load_lb": load_lb,
        "interval_miles": interval,
        "recommended_id": best["id"] if best else None,
        "reason": reason,
        "routing_note": routing_note,
        "weather_source": sources(all_forecasts),
        "routes": ordered,
        "corridor": _corridor(routes),
    }


def _checkpoint(index, mile, point, eta, forecast, load_lb):
    wind, gust, rain, snow = forecast.at(eta.timestamp())
    wind, rain, snow = round_reading(wind, rain, snow)
    risk = assess(wind, rain, snow, load_lb)
    return {
        "index": index,
        "mile": round(mile, 1),
        "lat": round(point[0], 5),
        "lon": round(point[1], 5),
        "eta": eta.isoformat(),
        "eta_local": eta.astimezone(local_zone(*point)).isoformat(),
        "eta_zone": eta.astimezone(local_zone(*point)).strftime("%Z"),
        "wind_mph": wind,
        "gust_mph": round(gust),
        "rain_in": rain,
        "snow_in": snow,
        "level": risk.overall,
        "wind_level": risk.wind,
        "rain_level": risk.rain,
        "snow_level": risk.snow,
        "load_adjusted": risk.load_adjusted,
    }


def _corridor(routes):
    """Points along every route. The client sends these back to ask for the heatmap, which
    keeps the API stateless and lets routes appear before the heatmap is ready."""
    points = {}
    for route in routes:
        for step in range(int(route.path.total_miles / CORRIDOR_STEP_MILES) + 2):
            (lat, lon), _ = route.path.at_mile(step * CORRIDOR_STEP_MILES)
            points[(round(lat, 1), round(lon, 1))] = None
    return [list(p) for p in points]


def forecast_window_ok(departure_local, lat, lon, max_days):
    now = datetime.now(UTC)
    departure = departure_local.replace(tzinfo=local_zone(lat, lon))
    return now - timedelta(hours=1) <= departure <= now + timedelta(days=max_days)
