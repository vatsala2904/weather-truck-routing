"""Backup forecasts from MET Norway (api.met.no), used when Open-Meteo refuses with a rate limit.

MET Norway is free, global and needs no key, but asks every app to identify itself and to cache.
It has one location per request, hourly values for about 2.5 days and 6-hourly after that, a
single precipitation amount (no rain/snow split) and gusts only around the Nordics. So:

- 6-hourly precipitation is spread evenly over its six hours, and wind is interpolated.
- Precipitation falls as snow at or below 0.5 °C, at the usual 10:1 snow-to-water ratio.
- Without a gust value, sustained wind stands in (risk uses sustained wind anyway).
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests
from django.conf import settings
from django.core.cache import cache

from . import ProviderError
from .http import Throttle, send, session

MPH_PER_MS = 2.23694
MM_PER_INCH = 25.4
SNOW_PER_WATER = 10
SNOW_BELOW_C = 0.5
CACHE_SECONDS = 30 * 60
THROTTLE = Throttle(0.06)  # MET Norway allows about 20 requests a second per app


def fetch(cells, first, last):
    """Hourly series for each (lat, lon) cell from epoch hour `first` to `last`, Open-Meteo style:
    {"wind": [...mph], "gust": [...], "rain": [...in/hr], "snow": [...in/hr]}. Missing hours are None."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        series = list(pool.map(_timeseries, cells))
    return [to_hourly(timeseries, first, last) for timeseries in series]


def _timeseries(point):
    lat, lon = point
    key = f"met:{lat:.2f}:{lon:.2f}"
    if (cached := cache.get(key)) is not None:
        return cached
    params = {"lat": f"{lat:.2f}", "lon": f"{lon:.2f}"}
    headers = {"User-Agent": settings.MET_NORWAY_USER_AGENT}
    try:
        response = send(
            THROTTLE, lambda: session.get(settings.MET_NORWAY_URL, params=params, headers=headers, timeout=20)
        )
    except requests.RequestException as error:
        raise ProviderError("The weather service didn't respond. Please try again in a minute.") from error
    if not response.ok:
        raise ProviderError("The weather services are busy right now. Please try again in a few minutes.")
    timeseries = response.json()["properties"]["timeseries"]
    cache.set(key, timeseries, CACHE_SECONDS)
    return timeseries


def to_hourly(timeseries, first, last):
    hours = range(first, last + 1)
    instants, rain, snow = {}, dict.fromkeys(hours, None), dict.fromkeys(hours, None)
    for entry in timeseries:
        hour = int(datetime.fromisoformat(entry["time"]).timestamp() // 3600)
        details, data = entry["data"]["instant"]["details"], entry["data"]
        wind = details.get("wind_speed")
        if wind is None:
            continue
        gust = details.get("wind_speed_of_gust") or wind
        instants[hour] = (wind * MPH_PER_MS, gust * MPH_PER_MS, details.get("air_temperature", 10.0))
        for span, block in ((1, "next_1_hours"), (6, "next_6_hours")):
            amount = data.get(block, {}).get("details", {}).get("precipitation_amount")
            if amount is None:
                continue
            per_hour = amount / span / MM_PER_INCH
            cold = instants[hour][2] <= SNOW_BELOW_C
            for ending in range(hour + 1, hour + span + 1):  # totals are for the hour ending then
                if ending in rain and rain[ending] is None:
                    rain[ending], snow[ending] = (0.0, per_hour * SNOW_PER_WATER) if cold else (per_hour, 0.0)
            break  # next_1_hours wins where both exist
    wind = [_interpolate(instants, hour, 0) for hour in hours]
    gust = [_interpolate(instants, hour, 1) for hour in hours]
    return {"wind": wind, "gust": gust, "rain": [rain[h] for h in hours], "snow": [snow[h] for h in hours]}


def _interpolate(instants, hour, index):
    if hour in instants:
        return instants[hour][index]
    before = max((h for h in instants if h < hour), default=None)
    after = min((h for h in instants if h > hour), default=None)
    if before is None or after is None:
        return None
    t = (hour - before) / (after - before)
    return instants[before][index] * (1 - t) + instants[after][index] * t
