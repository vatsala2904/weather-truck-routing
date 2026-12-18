"""Truck routes from Valhalla."""

from collections import defaultdict

import requests
from django.conf import settings

from . import ProviderError
from .cached import cached_json
from .geometry import RoutePath, decode_polyline, haversine
from .http import Throttle, send, session

TRACTOR_TRAILER_LB = 33_000  # typical empty tractor and dry van
LB_PER_TONNE = 2204.62


THROTTLE = Throttle(1.0)  # the public server asks for about one request a second


class Unavailable(ProviderError):
    """Valhalla can't serve this trip, but another router might."""


def fetch(points, load_lb, count, avoid=()):
    """Return [(RoutePath, {road name: miles})], fastest first. `avoid` is a list of polygons,
    each a closed ring of (lat, lon), that the route must not enter."""
    locations = [{"lat": round(lat, 5), "lon": round(lon, 5)} for lat, lon in points]
    for via in locations[1:-1]:
        via.update(type="through", search_filter={"min_road_class": "primary"})
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round((load_lb + TRACTOR_TRAILER_LB) / LB_PER_TONNE, 1)}},
        "units": "miles",
        "alternates": count - 1,
    }
    if avoid:
        body["exclude_polygons"] = [[[round(lon, 5), round(lat, 5)] for lat, lon in ring] for ring in avoid]
    data = cached_json("valhalla", body, lambda: _post(body))
    return [_parse(trip) for trip in [data["trip"], *(a["trip"] for a in data.get("alternates", []))]]


def _post(body):
    try:
        response = send(THROTTLE, lambda: session.post(f"{settings.VALHALLA_URL}/route", json=body, timeout=15))
        if response.ok:
            return response.json()
    except requests.RequestException as error:
        raise Unavailable("The routing service didn't respond. Please try again in a minute.") from error
    raise Unavailable("No truck route was found between these places.")


def _parse(trip):
    """Time each manoeuvre separately, so slow city miles and fast highway miles keep their own
    speeds. Checkpoint ETAs, and so the weather we look up, depend on this."""
    points, miles, seconds, road_miles = [], [0.0], [0.0], defaultdict(float)
    for leg in trip["legs"]:
        shape = decode_polyline(leg["shape"])
        if not points:
            points.append(shape[0])
        for step in leg["maneuvers"]:
            first, last = step["begin_shape_index"], step["end_shape_index"]
            for name in step.get("street_names", [])[:1]:
                road_miles[name] += step["length"]
            if last <= first:
                continue
            pieces = [haversine(shape[i], shape[i + 1]) for i in range(first, last)]
            measured = sum(pieces) or 1.0
            for i, piece in zip(range(first, last), pieces, strict=True):
                points.append(shape[i + 1])
                miles.append(miles[-1] + step["length"] * piece / measured)
                seconds.append(seconds[-1] + step["time"] * piece / measured)
    return RoutePath(points, miles, seconds), dict(road_miles)
