"""One shared HTTP session. Public OpenStreetMap services ask apps to identify themselves and
reject the default python-requests user agent."""

import threading
import time

import requests

session = requests.Session()
session.headers["User-Agent"] = "weather-truck-routing/1.0"


class Throttle:
    """Space requests to a free public API, across threads: its fair-use limit is per caller."""

    def __init__(self, gap_seconds):
        self.gap, self.lock, self.last = gap_seconds, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            delay = self.last + self.gap - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.last = time.monotonic()


def send(throttle, request, retry_after=2.0):
    """Make a throttled request; on 429 or a 5xx, wait and try once more."""
    throttle.wait()
    response = request()
    if response.status_code == 429 or response.status_code >= 500:
        time.sleep(retry_after)
        throttle.wait()
        response = request()
    return response
