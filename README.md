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

## Brief checklist

| The brief asks for | Where it happens |
|---|---|
| Origin, destination, departure date and time, load weight | Form on the left; place search worldwide, departure in the origin's local time |
| 3 route options from a routing API | Valhalla truck routing (OSRM for very long trips), `services/routing.py` |
| Weather every 10 / 25 / 50 miles at the truck's ETA | `services/planner.py` and `services/weather.py`; each checkpoint has its own ETA and local time |
| Risk from the wind, rain and snow table | `risk.py`, unit-tested at every band edge |
| Load rules (30,000 / 40,000 lb) | `risk.py`; the checkpoint card says when load raised the level |
| Recommend by Severe miles, High miles, average risk, time | `recommend.py`, with a plain-English reason |
| Routes, checkpoints, risk levels, ETAs, summaries on a map | Map: click a route for its summary, a checkpoint for its weather |
| Weather heatmap along the corridor, 0-48 h slider | Forecast bar under the map: play, scrub, or pick Wind, Rain or Snow |

## Using the map

- The recommended route is drawn in risk colours; the others are dashed. Click or tap a route to
  select it and see its summary: time, distance, arrival, worst risk and miles at each level.
- Click or tap a checkpoint for its ETA, wind (with gusts), rain, snow and level.
- The heatmap shows the whole corridor at the slider's hour. Checkpoints show the weather when the
  truck gets there.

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

1. **Routes.** Valhalla returns truck routes for the load's gross weight. When it finds fewer than
   three, extra routes are found through points beside the main route, then by avoiding a small box
   on the main road. Near-duplicates and out-and-back detours are dropped.
2. **Checkpoints.** Every 10, 25 or 50 miles, plus the destination. ETAs add up the time of each road
   section, so slow city miles and fast highway miles aren't averaged together.
3. **Weather.** Open-Meteo's hourly forecast at each checkpoint's ETA. Wind is interpolated between
   hours. Rain and snow are totals for the hour they fell in. If Open-Meteo refuses with a rate
   limit, MET Norway answers for the next ten minutes, and the page credits whichever was used.
4. **Risk.** The brief's wind, rain, snow and load rules. A checkpoint takes its worst condition.
5. **Recommendation.** Fewest No Travel miles, then Severe, then High, then lowest average risk, then
   shortest time (see "Balancing risk and time" below).
6. **Heatmap.** One request returns all 49 hours for a grid along the corridor. The browser draws each
   frame on a canvas, so the slider never waits for the network.
7. **When something fails.** Every error carries a code (`input`, `no_route`, `forecast_range`,
   `busy`), and the page shows a card that says what happened and what to do, with Try again or Try a
   sample trip. Every request has a time limit. If the server is waking up, the page polls
   `/api/health` for up to 90 seconds and then sends the trip once more. The last good result stays on
   screen during a new search, and if only the forecast map fails the routes stay usable.
8. **Which version is live.** `/api/health` returns the deployed commit (`revision`), also shown at the
   bottom of the sidebar. The HTML is revalidated on every visit and the hashed JS/CSS are cached for
   good, so a refresh after a deploy always gets the new build.

| Where | What |
|---|---|
| `backend/trips/risk.py` | Risk and load rules (pure functions) |
| `backend/trips/recommend.py` | Miles per level and route ranking (pure functions) |
| `backend/trips/services/planner.py` | The pipeline above, end to end |
| `backend/trips/services/` | Routing, weather, place search, heatmap grid and the provider check |
| `frontend/src/map/heatmapRenderer.ts` | Canvas heatmap |
| `frontend/src/components/` | Form, route cards, error card, map and forecast bar |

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
  hosted app shares its IP. MET Norway is the weather backup: it has one precipitation amount, so
  it counts as snow at or below 0.5 °C (10:1), and gusts only around the Nordics. Requests are spaced (about 1 per second for the routers) and retried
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
- Free APIs are rate-limited per IP, and a hosted app shares its IP. Open-Meteo counts every location,
  so a trip asks for at most 150 checkpoint places and 100 heatmap places (about 140-230 in all),
  responses are cached, and a 429 gets one polite retry. Heavy use can still hit the daily limit.
- The server runs one gunicorn worker to fit the free 512 MB plan (two workers ran out of memory).

## Next

- Hours-of-service breaks in the ETAs.
- "Best time to leave": rerun the plan for departures over the next 12 hours and suggest the safest.
- A dispatch assistant that answers questions like "what if I leave 3 hours later?" by calling this
  planner as a tool, so the rules stay exact and the answers stay grounded.

Data: OpenStreetMap contributors, Open-Meteo, MET Norway, OpenFreeMap.
