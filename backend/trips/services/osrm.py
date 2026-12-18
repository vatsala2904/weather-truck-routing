"""Routes from OSRM, for long trips and as a backup.

OSRM has no truck profile. Its times are still usable: on Chicago to Denver its public server
averages about 57 mph, slower than Valhalla's truck time for the same trip.
"""

from collections import defaultdict

import requests
from django.conf import settings

from . import ProviderError
from .cached import cached_json
from .geometry import RoutePath, decode_polyline
from .http import Throttle, send, session

METRES_PER_MILE = 1609.344

THROTTLE = Throttle(1.0)  # the demo server's fair-use limit is about one request a second


def fetch(points, _load_lb, count):
    """Return [(RoutePath, {road name: miles})], fastest first."""
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    params = {
        "overview": "full",
        "geometries": "polyline6",
        "annotations": "duration,distance",
        "steps": "true",
        "continue_straight": "true",
    }
    if count > 1:
        params["alternatives"] = count
    data = cached_json("osrm", {"path": path, **params}, lambda: _get(path, params))
    return [_parse(route) for route in data["routes"]]


def _get(path, params):
    try:
        response = send(
            THROTTLE, lambda: session.get(f"{settings.OSRM_URL}/route/v1/driving/{path}", params=params, timeout=20)
        )
    except requests.RequestException as error:
        raise ProviderError("The routing service didn't respond. Please try again in a minute.") from error
    if response.status_code == 400:
        raise ProviderError("No route was found between these places.", code="no_route")
    if not response.ok:
        raise ProviderError("The routing service is busy. Please try again in a minute.")
    data = response.json()
    # Keep only what _parse needs: full step data for a coast-to-coast trip is several MB.
    return {
        "routes": [
            {
                "geometry": route["geometry"],
                "legs": [
                    {
                        "annotation": {k: leg["annotation"][k] for k in ("duration", "distance")},
                        "steps": [{k: s.get(k) for k in ("ref", "name", "distance")} for s in leg["steps"]],
                    }
                    for leg in route["legs"]
                ],
            }
            for route in data["routes"]
        ]
    }


def _parse(route):
    shape = decode_polyline(route["geometry"])
    segments, leg_ends, road_miles, index = [], [], defaultdict(float), 0
    for leg in route["legs"]:
        for metres, secs in zip(leg["annotation"]["distance"], leg["annotation"]["duration"], strict=True):
            if index + 1 < len(shape):
                segments.append((shape[index], shape[index + 1], metres / METRES_PER_MILE, secs))
            index += 1
        leg_ends.append(len(segments))
        for step in leg["steps"]:
            road = (step["ref"] or step["name"] or "").split(";")[0]
            if road:
                road_miles[road] += step["distance"] / METRES_PER_MILE
    for via in leg_ends[:-1]:
        segments = _trim_spur(segments, via)
    points, miles, seconds = [shape[0]], [0.0], [0.0]
    for _, end, length, secs in segments:
        points.append(end)
        miles.append(miles[-1] + length)
        seconds.append(seconds[-1] + secs)
    return RoutePath(points, miles, seconds), dict(road_miles)


def _trim_spur(segments, via):
    """A via point off the highway adds a drive out and back along the same road. Cut it."""
    out, back = via, via
    while out > 0 and back < len(segments) and segments[out - 1][0] == segments[back][1]:
        out, back = out - 1, back + 1
    return segments[:out] + segments[back:]
