import hashlib
import json

from django.core.cache import cache

DAY = 60 * 60 * 24


def cached_json(prefix, request, fetch):
    """Cache a provider response by its exact request. Errors raise, so they are never cached."""
    key = f"{prefix}:" + hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    data = cache.get(key)
    if data is None:
        data = fetch()
        cache.set(key, data, DAY)
    return data
