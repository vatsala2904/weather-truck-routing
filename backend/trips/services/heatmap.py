"""Hourly risk grid along the trip corridor.

All 49 hours go to the browser in one response, so moving the slider never waits on the
network. Grid rows are even in Web Mercator, which lets the map draw the grid as an image
without distortion.
"""

from datetime import timedelta
from math import atan, degrees, exp, log, pi, radians, tan

import numpy as np

from ..risk import RAIN_BANDS, SNOW_BANDS, WIND_BANDS, rain_risk, round_reading, severity, snow_risk, wind_risk
from .weather import get_forecasts

CORRIDOR_MILES = 40
MAX_CELLS = 100  # forecast points; the browser smooths between them (see weather.py on limits)
MIN_STEP, STEP_GROWTH = 0.12, 1.15  # degrees


def build(corridor, departure, load_lb, hours):
    west, north, step, mask = _grid(np.array(corridor, dtype=float))
    rows, cols = mask.shape
    cells = [(int(r), int(c)) for r, c in zip(*np.nonzero(mask), strict=True)]
    points = [(_lat(north - (r + 0.5) * step), west + (c + 0.5) * step) for r, c in cells]
    forecasts = get_forecasts(points, departure, departure + timedelta(hours=hours))

    frames = {"wind": [], "rain": [], "snow": []}
    for hour in range(hours + 1):
        moment = departure.timestamp() + hour * 3600
        readings = (forecast.at(moment) for forecast in forecasts)
        conditions = [round_reading(wind, rain, snow) for wind, _gust, rain, snow in readings]
        frames["wind"].append([round(severity(w, WIND_BANDS, wind_risk(w, load_lb)), 2) for w, _, _ in conditions])
        frames["rain"].append([round(severity(r, RAIN_BANDS, rain_risk(r)), 2) for _, r, _ in conditions])
        frames["snow"].append([round(severity(s, SNOW_BANDS, snow_risk(s)), 2) for _, _, s in conditions])
    return {
        "bounds": {
            "west": west,
            "east": west + cols * step,
            "north": _lat(north),
            "south": _lat(north - rows * step),
        },
        "rows": rows,
        "cols": cols,
        "cells": [r * cols + c for r, c in cells],
        "hours": hours,
        "frames": frames,
    }


def _grid(corridor):
    """Smallest cell size that keeps the corridor within MAX_CELLS forecast points."""
    lats, lons = corridor[:, 0], corridor[:, 1]
    pad_lat = CORRIDOR_MILES / 69
    pad_lon = pad_lat / np.cos(np.radians(np.abs(lats).max()))
    west, east = lons.min() - pad_lon, lons.max() + pad_lon
    north, south = _mercator(lats.max() + pad_lat), _mercator(lats.min() - pad_lat)
    step = MIN_STEP
    while True:
        cols, rows = int((east - west) / step) + 1, int((north - south) / step) + 1
        if rows * cols < 60_000:
            grid_lat = np.array([_lat(north - (r + 0.5) * step) for r in range(rows)])
            grid_lon = west + (np.arange(cols) + 0.5) * step
            nearest = np.full((rows, cols), np.inf)
            for lat, lon in corridor:
                dy = (grid_lat - lat)[:, None] * 69
                dx = (grid_lon - lon)[None, :] * 69 * np.cos(np.radians(lat))
                np.minimum(nearest, dx * dx + dy * dy, out=nearest)
            mask = nearest <= max(CORRIDOR_MILES, step * 69 * 0.75) ** 2
            if mask.sum() <= MAX_CELLS:
                return float(west), float(north), step, mask
        step *= STEP_GROWTH


def _mercator(lat):
    return degrees(log(tan(pi / 4 + radians(lat) / 2)))


def _lat(mercator_degrees):
    return degrees(2 * atan(exp(radians(mercator_degrees))) - pi / 2)
