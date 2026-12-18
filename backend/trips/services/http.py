"""One shared HTTP session. Public OpenStreetMap services ask apps to identify themselves and
reject the default python-requests user agent."""
import requests

session = requests.Session()
session.headers["User-Agent"] = "weather-truck-routing/1.0"
