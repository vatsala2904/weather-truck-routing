"""A live check of the free providers, so a deploy can be verified end to end."""

import requests
from django.conf import settings

from .http import session

CHICAGO, NEARBY = (41.88, -87.63), (41.90, -87.65)


def _valhalla():
    locations = [{"lat": lat, "lon": lon} for lat, lon in (CHICAGO, NEARBY)]
    return session.post(f"{settings.VALHALLA_URL}/route", json={"locations": locations, "costing": "truck"}, timeout=15)


def _osrm():
    path = ";".join(f"{lon},{lat}" for lat, lon in (CHICAGO, NEARBY))
    return session.get(f"{settings.OSRM_URL}/route/v1/driving/{path}", timeout=15)


def _open_meteo():
    params = {"latitude": CHICAGO[0], "longitude": CHICAGO[1], "hourly": "wind_speed_10m", "forecast_days": 1}
    return session.get(settings.OPEN_METEO_URL, params=params, timeout=15)


PROBES = {"valhalla": _valhalla, "osrm": _osrm, "open_meteo": _open_meteo}


def check():
    """{provider: {"ok": bool, "status": int, "seconds": float}} or {"ok": False, "error": ...}."""
    report = {}
    for name, probe in PROBES.items():
        try:
            response = probe()
        except requests.RequestException as error:
            report[name] = {"ok": False, "error": type(error).__name__}
            continue
        report[name] = {
            "ok": response.ok,
            "status": response.status_code,
            "seconds": round(response.elapsed.total_seconds(), 2),
        }
    return report
