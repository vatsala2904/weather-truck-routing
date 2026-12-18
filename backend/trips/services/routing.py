"""Three route options between two places.

Valhalla is the main source because it has a truck profile (weight, height, truck speeds). Its
public server refuses trips over 1,500 km, so long trips, and any time it is down, use OSRM.

Both routers return "up to" N alternatives, and often only two on long US trips. When that
happens we ask for more routes through a point placed to one side of the main route.
"""
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from math import cos, radians

from . import ProviderError, osrm, valhalla
from .geometry import RoutePath, haversine

ROUTE_COUNT = 3
VALHALLA_MAX_MILES = 930  # straight line
MAX_DETOUR = 1.6  # ignore extra routes over 60% slower than the fastest
MAX_OVERLAP = 0.85  # ignore extra routes that mostly repeat one we already have
NEAR_DUPLICATE_OVERLAP = 0.98
MIN_NAMED_SHARE = 0.04
MAX_BACKTRACK = 0.06  # a via point down a dead end makes the route drive out and back
# (position along the route, sideways offset as a share of trip length)
SIDE_POINTS = ((0.5, 0.12), (0.5, -0.12), (0.4, 0.2), (0.6, -0.2), (0.5, 0.06), (0.5, -0.06), (0.5, 0.3), (0.5, -0.3))

# Some trips have one obvious road and no side road for a via point to land on (Boise to
# Winnemucca is US-95 for 250 miles). Then we ask Valhalla to avoid a small box on the main road,
# which makes it choose the next real corridor. Its public server caps a box at 10 km around.
AVOID_POSITIONS = (0.5, 0.7, 0.3)
AVOID_HALF_MILES = 0.3
AVOID_MAX_DETOUR = 2.0

TRUCK_NOTE = "Routes use a truck profile and your load weight."
CAR_NOTE = "Long trip or backup routing: these routes don't check truck height or weight limits."


@dataclass
class Route:
    path: RoutePath
    road_miles: dict = field(default_factory=dict)
    name: str = ""


def get_routes(origin, destination, load_lb):
    """Return (routes, note about how they were made).

    Three routes when the roads allow it. Some places (mountain towns, islands) have only one or
    two real roads between them: then we show those with a note rather than invent a detour.
    """
    fallback = None
    if haversine(origin, destination) <= VALHALLA_MAX_MILES:
        try:
            routes = _three_routes(valhalla.fetch, origin, destination, load_lb)
            if len(routes) == ROUTE_COUNT:
                return routes, TRUCK_NOTE
            fallback = (routes, TRUCK_NOTE)
        except valhalla.Unavailable:
            pass
    try:
        routes = _three_routes(osrm.fetch, origin, destination, load_lb)
    except ProviderError:
        if fallback is None:
            raise
        routes = []
    if len(routes) == ROUTE_COUNT or fallback is None:
        return routes, _with_count(CAR_NOTE, routes)
    return fallback[0], _with_count(fallback[1], fallback[0])


def _with_count(note, routes):
    if len(routes) >= ROUTE_COUNT:
        return note
    if len(routes) == 1:
        return f"Only one practical road links these places, so one route is shown. {note}"
    return f"Only two practical roads link these places, so two routes are shown. {note}"


def _three_routes(fetch, origin, destination, load_lb):
    routes = []
    for path, roads in fetch([origin, destination], load_lb, ROUTE_COUNT):
        if not any(_near_duplicate(path, route.path) for route in routes):
            routes.append(Route(path, roads))
        if len(routes) == ROUTE_COUNT:
            break
    if not routes:
        raise ProviderError("No route was found between these places.")
    if len(routes) < ROUTE_COUNT:
        _add_side_routes(fetch, routes, origin, destination, load_lb)
    name_routes(routes)
    return routes


def _add_side_routes(fetch, routes, origin, destination, load_lb):
    main = routes[0].path
    fastest = min(r.path.total_seconds for r in routes)
    spare = []

    def fetch_candidate(side_point):
        position, offset = side_point
        via = _side_point(main, origin, destination, position, offset)
        try:
            return Route(*fetch([origin, via, destination], load_lb, 1)[0])
        except ProviderError:
            return None  # for example, the point landed in a lake

    # Alternative requests are independent. Running them concurrently prevents a weak public
    # provider from turning six 30-second timeouts into a multi-minute loading screen.
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(fetch_candidate, side_point) for side_point in SIDE_POINTS]
        candidates = (future.result() for future in futures)
        for candidate in candidates:
            if candidate is None or _backtrack_share(candidate.path) > MAX_BACKTRACK:
                continue
            if candidate.path.total_seconds > fastest * MAX_DETOUR:
                continue
            overlap = max(_overlap(candidate.path, route.path) for route in routes)
            if overlap <= MAX_OVERLAP:
                routes.append(candidate)
            else:
                spare.append((overlap, candidate))
            if len(routes) == ROUTE_COUNT:
                for future in futures:
                    future.cancel()
                break
    if len(routes) < ROUTE_COUNT and fetch is valhalla.fetch:
        for position in AVOID_POSITIONS:
            (lat, lon), _ = main.at_mile(main.total_miles * position)
            try:
                candidate = Route(*fetch([origin, destination], load_lb, 1, avoid=[_box(lat, lon, AVOID_HALF_MILES)])[0])
            except ProviderError:
                continue
            if candidate.path.total_seconds > fastest * AVOID_MAX_DETOUR or _backtrack_share(candidate.path) > MAX_BACKTRACK:
                continue
            overlap = max(_overlap(candidate.path, route.path) for route in routes)
            if overlap <= MAX_OVERLAP:
                routes.append(candidate)
            else:
                spare.append((overlap, candidate))
            if len(routes) == ROUTE_COUNT:
                break
    # Short trips can have little real choice: fall back to the least similar ones we saw.
    spare.sort(key=lambda item: item[0])
    for _, candidate in spare:
        if len(routes) == ROUTE_COUNT:
            break
        if not any(_near_duplicate(candidate.path, route.path) for route in routes):
            routes.append(candidate)


def _side_point(path, origin, destination, position, offset):
    """A point beside the route, offset at right angles to the origin-destination line."""
    (lat, lon), _ = path.at_mile(path.total_miles * position)
    squeeze = cos(radians(lat))
    d_lat, d_lon = destination[0] - origin[0], (destination[1] - origin[1]) * squeeze
    return lat + d_lon * offset, lon - d_lat * offset / squeeze


def _box(lat, lon, half_miles):
    """A closed square ring of (lat, lon) around a point."""
    d_lat = half_miles / 69.0
    d_lon = half_miles / (69.0 * cos(radians(lat)))
    return [(lat - d_lat, lon - d_lon), (lat - d_lat, lon + d_lon), (lat + d_lat, lon + d_lon),
            (lat + d_lat, lon - d_lon), (lat - d_lat, lon - d_lon)]


def _overlap(a, b):
    """Share of route a that runs within about a mile of route b."""
    grid = set()
    for step in range(int(b.total_miles / 0.5) + 1):
        (lat, lon), _ = b.at_mile(step * 0.5)
        row, col = round(lat / 0.015), round(lon / 0.02)
        grid.update((row + i, col + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
    samples = [a.at_mile(a.total_miles * i / 200)[0] for i in range(201)]
    return sum((round(lat / 0.015), round(lon / 0.02)) in grid for lat, lon in samples) / len(samples)


def _backtrack_share(path, step=0.25, gap=3.0):
    """Share of the route that drives over road it already used more than `gap` miles earlier."""
    first_seen, repeated, count = {}, 0, int(path.total_miles / step) + 1
    for i in range(count):
        mile = i * step
        (lat, lon), _ = path.at_mile(mile)
        cell = (round(lat / 0.004), round(lon / 0.005))
        seen = first_seen.setdefault(cell, mile)
        repeated += mile - seen > gap
    return repeated / count


def _near_duplicate(a, b):
    shortest, longest = sorted((a.total_miles, b.total_miles))
    return shortest >= 0.98 * longest and min(_overlap(a, b), _overlap(b, a)) >= NEAR_DUPLICATE_OVERLAP


def clean_road(name):
    """'I 76 West' -> 'I-76'"""
    name = re.sub(r"\s+(North|South|East|West|Expr|TEXpress)(bound)?$", "", name.strip())
    return re.sub(r"^(I|US|[A-Z]{1,2}) (\d)", r"\1-\2", name)


def name_routes(routes):
    """Name each route by its main road plus the road that most sets it apart."""
    totals = []
    for route in routes:
        merged = defaultdict(float)
        for road, miles in route.road_miles.items():
            merged[clean_road(road)] += miles
        totals.append(merged)
    used = set()
    for route, roads in zip(routes, totals):
        others = [t for t in totals if t is not roads]
        main = max(roads, key=roads.get, default="")
        unique = {r: m - max((o.get(r, 0) for o in others), default=0) for r, m in roads.items() if r != main}
        second = max(unique, key=unique.get, default="")
        if unique.get(second, 0) < MIN_NAMED_SHARE * route.path.total_miles:
            second = ""  # don't name a 900-mile route after the street it starts on
        name = " and ".join(filter(None, (main, second))) or "Direct"
        route.name = name
        suffix = 2
        while route.name in used:
            route.name = f"{name} (option {suffix})"
            suffix += 1
        used.add(route.name)
