"""Place search: Photon (streets and cities), with Open-Meteo (cities) as a backup."""

import requests
from django.conf import settings
from django.core.cache import cache

from . import ProviderError
from .http import session

LIMIT = 6


def search(query):
    key = "geo:global:" + query.lower().encode().hex()[:200]
    if (cached := cache.get(key)) is not None:
        return cached
    answered = False
    for provider in (_photon, _open_meteo):
        try:
            places = provider(query)
        except (requests.RequestException, ValueError):
            continue
        answered = True
        if places:
            cache.set(key, places, 60 * 60 * 24)
            return places
    if not answered:
        raise ProviderError("Place search isn't responding. Please try again.")
    return []


def _photon(query):
    params = {"q": query, "limit": LIMIT, "lang": "en"}
    response = session.get(settings.PHOTON_URL, params=params, timeout=5)
    response.raise_for_status()
    found = []
    for feature in response.json()["features"]:
        info, (lon, lat) = feature["properties"], feature["geometry"]["coordinates"]
        street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
        parts = (info.get("name") or street, info.get("city"), info.get("state"), info.get("countrycode"))
        found.append((parts, lat, lon))
    return _unique(found)


def _open_meteo(query):
    """Matches city names only, so 'Boston, MA' or 'Boston Massachusetts' is searched as
    'Boston' and the rest of the text picks between the Bostons."""
    words = query.replace(",", " ").split()
    for size in range(len(words), 0, -1):
        name, rest = " ".join(words[:size]), [w.lower() for w in words[size:]]
        params = {"name": name, "count": 50, "language": "en"}
        response = session.get(settings.OPEN_METEO_GEOCODING_URL, params=params, timeout=5)
        response.raise_for_status()
        results = response.json().get("results", [])
        if results:
            in_state = [r for r in results if rest and all(w in r.get("admin1", "").lower() for w in rest)]
            chosen = in_state or results
            return _unique(
                [((r["name"], r.get("admin1"), r["country_code"]), r["latitude"], r["longitude"]) for r in chosen]
            )
    return []


def _unique(found):
    places = {}
    for parts, lat, lon in found:
        label = ", ".join(dict.fromkeys(p for p in parts if p))
        if label:
            places.setdefault(label, {"label": label, "lat": lat, "lon": lon})
    return list(places.values())[:LIMIT]
