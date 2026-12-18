"""Hourly forecasts from Open-Meteo, fetched in batches and cached per grid cell.

The free API allows 600 locations a minute. Nearby points share a cell, and cells grow on very
long trips, so one trip plus its heatmap stays inside that limit.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil, floor

import requests
from django.conf import settings
from django.core.cache import cache

from . import ProviderError
from .http import Throttle, send, session

# Open-Meteo's free tier counts every location as one call (600 a minute, 5,000 an hour,
# 10,000 a day per IP, and a hosted app shares its IP). Checkpoints share a weather cell when
# they are close, and cells grow on long trips, so a trip asks for at most 150 places. Only
# cross-country trips need cells near the largest size.
CELL_SIZES = (0.1, 0.15, 0.2, 0.3, 0.45, 0.6, 0.8, 1.0)  # degrees; 0.1 is about 7 miles
MAX_LOCATIONS = 150
BATCH_SIZE = 100
THROTTLE = Throttle(0.5)  # Open-Meteo counts each location; space big batches out
CACHE_SECONDS = 30 * 60
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")


@dataclass
class Forecast:
    start: int  # epoch hour of the first value
    wind: list
    gust: list
    rain: list
    snow: list

    def at(self, epoch_seconds):
        """Conditions at a moment. Wind is an instant value, so interpolate between hours.
        Rain and snow are totals for the hour *ending* at each timestamp, so round up."""
        position = epoch_seconds / 3600 - self.start
        lower, upper = floor(position), ceil(position)
        t = position - lower
        wind = self._get(self.wind, lower) * (1 - t) + self._get(self.wind, upper) * t
        gust = self._get(self.gust, lower) * (1 - t) + self._get(self.gust, upper) * t
        return wind, gust, self._get(self.rain, upper), self._get(self.snow, upper)

    @staticmethod
    def _get(values, index):
        if not 0 <= index < len(values) or values[index] is None:
            raise ProviderError("The weather forecast doesn't cover the whole trip. Choose an earlier departure.")
        return values[index]


def cell(point, size):
    """Centre of the grid cell a point falls in."""
    return round(round(point[0] / size) * size, 2), round(round(point[1] / size) * size, 2)


def get_forecasts(points, start, end):
    """Return one Forecast per point, in order, covering start..end (aware datetimes)."""
    for size in CELL_SIZES:
        cells = [cell(p, size) for p in points]
        if len(set(cells)) <= MAX_LOCATIONS:
            break
    first = int(start.timestamp() // 3600)
    last = ceil(end.timestamp() / 3600) + 1
    keys = {c: f"wx:{c[0]}:{c[1]}:{first}:{last}" for c in set(cells)}
    cached = cache.get_many(keys.values())
    found = {c: cached[k] for c, k in keys.items() if k in cached}
    missing = sorted(c for c in keys if c not in found)
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for batch, forecasts in zip(batches, pool.map(lambda b: _fetch(b, first, last), batches), strict=True):
            fresh = dict(zip(batch, forecasts, strict=True))
            found.update(fresh)
            cache.set_many({keys[c]: f for c, f in fresh.items()}, CACHE_SECONDS)
    return [found[c] for c in cells]


def _fetch(cells, first, last):
    stamp = lambda hour: (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M")
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in cells),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in cells),
        "hourly": ",".join(FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_hour": stamp(first),
        "end_hour": stamp(last),
    }
    try:
        response = send(THROTTLE, lambda: session.get(settings.OPEN_METEO_URL, params=params, timeout=30))
    except requests.RequestException as error:
        raise ProviderError("The weather service didn't respond. Please try again in a minute.") from error
    if response.status_code == 429:
        raise ProviderError(
            "The free weather service's limit was reached. Wait a minute, or use a wider checkpoint interval."
        )
    if not response.ok:
        raise ProviderError("The weather service couldn't forecast this trip. Please try again.")
    data = response.json()
    results = data if isinstance(data, list) else [data]
    if len(results) != len(cells):
        raise ProviderError("The weather service returned incomplete data. Please try again.")
    return [_parse(result["hourly"], first) for result in results]


def _parse(hourly, first):
    rain = [None if r is None else r + (s or 0) for r, s in zip(hourly["rain"], hourly["showers"], strict=True)]
    return Forecast(first, hourly["wind_speed_10m"], hourly["wind_gusts_10m"], rain, hourly["snowfall"])
