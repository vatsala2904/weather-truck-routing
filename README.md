# Weather-Aware Truck Routing

Helps a truck driver pick the safest of three routes, using the weather forecast **for the time the
truck reaches each point**, the load weight and the travel time.

React, TypeScript, Material UI and MapLibre on the front; Django REST Framework on the back.
No API keys or database needed.

**Live app:** https://weather-truck-routing-xyd6.onrender.com (free hosting: the first visit after
a quiet spell can take about 50 seconds to wake up).

**Try this trip** to see every risk rule: Boise, Idaho to Winnemucca, Nevada, departing
20 Dec 2026 at 1:00 PM, checkpoints every 10 miles. At 20,000 lb the 35-44 mph winds are High;
at 42,000 lb they become Severe, and a 45-54 mph stretch becomes No Travel. (Forecasts change, so
the exact miles may differ.)

`GET /api/health/providers` checks that the routing and weather services answer from the server.

## Run it

```bash
# API: http://localhost:8000
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DJANGO_DEBUG=1 .venv/bin/python manage.py runserver

# App: http://localhost:5173 (second terminal)
cd frontend
npm install && npm run dev
```

Tests: `DJANGO_DEBUG=1 .venv/bin/python manage.py test` in `backend`, `npm test` in `frontend`.
Lint: `pip install -r requirements-dev.txt`, then `ruff check . && ruff format --check .` in `backend`;
TypeScript runs in strict mode. GitHub Actions runs all of these on every push.

Production is one container, with Django serving the built React app:
`docker build -t truck-routing . && docker run -p 8000:8000 -e DJANGO_SECRET_KEY=change-me truck-routing`.
`render.yaml` deploys the same container to Render.

## How it works

1. **Routes.** Valhalla returns truck routes for the load's gross weight. It often finds only two, so
   extra routes are requested through a point beside the main one, and near-duplicates are dropped.
2. **Checkpoints.** Every 10, 25 or 50 miles, plus the destination. ETAs add up the time of each road
   section, so slow city miles and fast highway miles aren't averaged together.
3. **Weather.** Open-Meteo's hourly forecast at each checkpoint's ETA. Wind is interpolated between
   hours. Rain and snow are totals for the hour they fell in.
4. **Risk.** The brief's wind, rain, snow and load rules. A checkpoint takes its worst condition.
5. **Recommendation.** Fewest Severe miles, then fewest High miles, lowest average risk, shortest time.
6. **Heatmap.** One request returns all 49 hours for a grid along the corridor. The browser draws each
   frame on a canvas, so the slider never waits for the network.

| Where | What |
|---|---|
| `backend/trips/risk.py` | Risk and load rules (pure functions) |
| `backend/trips/recommend.py` | Miles per level and route ranking (pure functions) |
| `backend/trips/services/planner.py` | The pipeline above, end to end |
| `backend/trips/services/` | Routing, weather, place search and heatmap grid |
| `frontend/src/map/heatmapRenderer.ts` | Canvas heatmap |
| `frontend/src/components/` | Form, route cards, map and forecast bar |

## Decisions where the brief was open

- **Between bands.** Wind is rounded to whole mph, since the bands are whole numbers. Rain of 0.25 in/hr
  is High, and exactly 1.00 is Severe, because No Travel is "> 1.00".
- **No Travel** isn't in the ranking list. Any route with a No Travel stretch ranks below all others, and
  if every route has one, the app recommends not leaving at that time.
- **Balancing risk and time.** Compare No Travel, Severe and High miles exactly, then
  distance-weighted average risk to one decimal (0-5 scale), then travel time. Without that
  rounding, a 0.002 difference from one checkpoint sent Los Angeles to New York on a route
  10 hours slower.
- **Always three real routes where roads allow.** Valhalla's alternatives come first, then routes
  through via points beside the main route. If those miss (Boise to Winnemucca is one highway with
  empty desert either side), Valhalla is asked to avoid a small box on the main road, which makes it
  choose the next real corridor. Routes that drive out and back down a dead end are rejected.
  If only one or two real roads exist (mountain towns, islands), the app shows those and says so.
- **Free public APIs.** Valhalla, OSRM and Open-Meteo are free and rate-limited per caller, and a
  hosted app shares its IP. Requests are spaced (about 1 per second for the routers) and retried
  once on 429 or 5xx; results are cached, so repeat trips answer in about a second.
- **Miles per level.** Each checkpoint stands for the road nearest to it, halfway to its neighbours.
- **Wind** means sustained wind. Gusts are shown on the map but don't change the level.
- **Slider hour 0** is the departure time. Departure is in the origin's local time, and each ETA is in the
  checkpoint's local time.

## Limits

- The free Valhalla server refuses trips over 1,500 km in a straight line. Those use OSRM, which has no
  truck profile, and the app says so.
- Driving time only: no traffic, fuel stops or hours-of-service breaks. With more time, breaks would come
  first, because they change which weather a driver meets on long trips.
- Free APIs are rate-limited. Responses are cached, and forecast points per trip are capped.

Data: OpenStreetMap contributors, Open-Meteo, OpenFreeMap.
