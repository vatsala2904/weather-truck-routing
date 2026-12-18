"""Distance and polyline helpers. Coordinates are (lat, lon); distances are miles."""
from bisect import bisect_left
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def decode_polyline(encoded, precision=6):
    points, index, lat, lon, factor = [], 0, 0, 0, 10**precision
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def simplify(points, tolerance=0.002):
    """Douglas-Peucker (iterative). Keeps the line's look while sending far fewer points."""
    if len(points) < 3:
        return list(points)
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (y1, x1), (y2, x2) = points[first], points[last]
        dy, dx = y2 - y1, x2 - x1
        length_sq = dx * dx + dy * dy
        worst, worst_index = 0.0, None
        for i in range(first + 1, last):
            y, x = points[i]
            t = 0 if length_sq == 0 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / length_sq))
            distance = (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2
            if distance > worst:
                worst, worst_index = distance, i
        if worst_index is not None and worst > tolerance**2:
            keep.add(worst_index)
            stack += [(first, worst_index), (worst_index, last)]
    return [points[i] for i in sorted(keep)]


class RoutePath:
    """A route line that can answer: where is the truck after N miles, and when?"""

    def __init__(self, points, miles, seconds):
        self.points, self.miles, self.seconds = points, miles, seconds

    @property
    def total_miles(self):
        return self.miles[-1]

    @property
    def total_seconds(self):
        return self.seconds[-1]

    def at_mile(self, mile):
        i = min(max(bisect_left(self.miles, mile), 1), len(self.miles) - 1)
        span = self.miles[i] - self.miles[i - 1]
        t = 0.0 if span == 0 else min(max((mile - self.miles[i - 1]) / span, 0.0), 1.0)
        mix = lambda a, b: a + (b - a) * t  # noqa: E731
        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        return (mix(lat1, lat2), mix(lon1, lon2)), mix(self.seconds[i - 1], self.seconds[i])

    def checkpoint_miles(self, interval):
        """0, interval, 2*interval ... and always the destination."""
        marks = [float(m) for m in range(0, int(self.total_miles) + 1, interval)]
        if len(marks) > 1 and self.total_miles - marks[-1] < interval * 0.2:
            marks.pop()  # don't put two checkpoints on top of each other at the end
        return [*marks, self.total_miles]
