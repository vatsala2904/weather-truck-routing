from datetime import UTC, datetime, timedelta
from itertools import pairwise
from unittest.mock import patch

import numpy as np
import requests
from django.test import SimpleTestCase

from trips.risk import Risk
from trips.services import ProviderError, geocoding, valhalla
from trips.services.geometry import RoutePath, decode_polyline, haversine, simplify
from trips.services.heatmap import MAX_CELLS, _grid
from trips.services.osrm import _trim_spur
from trips.services.planner import plan_trip
from trips.services.routing import Route, clean_road, get_routes, name_routes
from trips.services.weather import MAX_LOCATIONS, Forecast, get_forecasts


class GeometryTests(SimpleTestCase):
    def test_haversine_chicago_to_denver(self):
        self.assertAlmostEqual(haversine((41.8781, -87.6298), (39.7392, -104.9903)), 919, delta=3)

    def test_decodes_the_reference_polyline(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        self.assertEqual(points, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])

    def test_simplify_drops_points_on_a_straight_line(self):
        self.assertEqual(simplify([(0, 0), (0, 1), (0, 2), (1, 2)]), [(0, 0), (0, 2), (1, 2)])

    def test_eta_follows_each_stretch_rather_than_an_average_speed(self):
        path = RoutePath([(0, 0), (0, 1), (0, 2)], [0, 10, 70], [0, 1800, 5400])
        self.assertEqual(path.at_mile(10)[1], 1800)
        self.assertEqual(path.at_mile(40)[1], 3600)

    def test_checkpoints_always_end_at_the_destination(self):
        path = RoutePath([(0, 0), (0, 1)], [0, 120], [0, 100])
        self.assertEqual(path.checkpoint_miles(50), [0, 50, 100, 120])
        path.miles = [0, 101]
        self.assertEqual(path.checkpoint_miles(50), [0, 50, 101])


class ForecastTests(SimpleTestCase):
    forecast = Forecast(start=100, wind=[10, 20, 30], gust=[10, 20, 30], rain=[0, 0.5, 0], snow=[0, 0, 2])

    def test_wind_is_interpolated_and_rain_uses_the_hour_it_fell_in(self):
        wind, _, rain, snow = self.forecast.at(100.5 * 3600)
        self.assertEqual((wind, rain, snow), (15, 0.5, 0))

    def test_times_outside_the_forecast_are_an_error_not_a_guess(self):
        with self.assertRaises(ProviderError):
            self.forecast.at(110 * 3600)


class ForecastBatchTests(SimpleTestCase):
    def test_a_coast_to_coast_trip_stays_within_the_location_budget(self):
        points = [(30 + i * 0.02, -120 + i * 0.05) for i in range(900)]
        start = datetime(2027, 1, 10, tzinfo=UTC)
        with (
            patch("trips.services.weather.cache.get_many", return_value={}),
            patch("trips.services.weather.cache.set_many"),
            patch("trips.services.weather._fetch", side_effect=lambda cells, *_: list(cells)) as fetch,
        ):
            self.assertEqual(len(get_forecasts(points, start, start)), 900)
        self.assertLessEqual(sum(len(call.args[0]) for call in fetch.call_args_list), MAX_LOCATIONS)


class HeatmapGridTests(SimpleTestCase):
    def test_long_corridors_stay_within_the_cell_budget(self):
        corridor = [(34 + i * 0.07, -118 + i * 0.44) for i in range(100)]
        mask = _grid(np.array(corridor))[3]
        self.assertTrue(0 < mask.sum() <= MAX_CELLS)


class PlanTests(SimpleTestCase):
    """The whole pipeline with fake providers: a short stormy route against a longer calm one."""

    def test_uses_weather_at_the_eta_and_picks_the_calm_route(self):
        stormy = Route(RoutePath([(41.0, -100.0), (41.0, -98.0)], [0, 100], [0, 7200]), name="Storm Rd")
        calm = Route(
            RoutePath([(41.0, -100.0), (39.0, -99.0), (41.0, -98.0)], [0, 80, 160], [0, 5400, 10800]), name="Calm Rd"
        )
        departure = datetime(2027, 1, 10, 8, 0)

        def forecasts(points, start, end):
            first = int(start.timestamp() // 3600)
            quiet = Forecast(first, [5] * 9, [5] * 9, [0] * 9, [0] * 9)
            # Wind at the stormy midpoint only rises one hour after departure.
            rising = Forecast(first, [5, 50, 5] + [5] * 6, [60] * 9, [0] * 9, [0] * 9)
            return [rising if p == (41.0, -99.0) else quiet for p in points]

        with (
            patch("trips.services.planner.get_routes", return_value=([stormy, calm], "note")),
            patch("trips.services.planner.get_forecasts", side_effect=forecasts),
        ):
            place = lambda lat, lon: {"label": "x", "lat": lat, "lon": lon}
            result = plan_trip(place(41.0, -100.0), place(41.0, -98.0), departure, 20_000, 50)

        self.assertEqual(result["recommended_id"], 2)
        storm = next(r for r in result["routes"] if r["id"] == 1)["checkpoints"][1]
        self.assertEqual((storm["wind_mph"], storm["level"]), (50, Risk.SEVERE))
        left, reached = (datetime.fromisoformat(t) for t in (result["departure_utc"], storm["eta"]))
        self.assertEqual(reached - left, timedelta(hours=1))
        self.assertTrue(result["departure_local"].startswith("2027-01-10T08:00:00-06:00"))  # Nebraska time


class RoutingTests(SimpleTestCase):
    def test_trims_the_out_and_back_to_a_via_point(self):
        a, b, off, c = (0, 0), (0, 1), (1, 1), (0, 2)
        segments = [(a, b, 1, 1), (b, off, 1, 1), (off, b, 1, 1), (b, c, 1, 1)]
        self.assertEqual(_trim_spur(segments, 2), [(a, b, 1, 1), (b, c, 1, 1)])

    def test_names_show_what_sets_a_route_apart(self):
        path = RoutePath([(0, 0), (0, 1)], [0, 1000], [0, 1])
        routes = [Route(path, {"I 80": 800, "I 76 West": 180}), Route(path, {"I 80": 500, "I 76": 180, "US 30": 300})]
        name_routes(routes)
        self.assertEqual([r.name for r in routes], ["I-80", "I-80 and US-30"])
        self.assertEqual(clean_road("Martin Luther King Jr Freeway"), "Martin Luther King Jr Freeway")

    def test_falls_back_to_osrm_and_tops_up_to_three_routes(self):
        def fake_osrm(points, _load, _count):
            via = points[1] if len(points) == 3 else (41.0, -99.0)
            path = RoutePath([points[0], via, points[-1]], [0, 60, 120], [0, 3600, 7200 + len(points)])
            return [(path, {f"Road {via}": 120})]

        with (
            patch("trips.services.valhalla.fetch", side_effect=valhalla.Unavailable("down")),
            patch("trips.services.osrm.fetch", side_effect=fake_osrm),
        ):
            routes, note = get_routes((41.0, -100.0), (41.0, -98.0), 20_000)
        self.assertEqual(len(routes), 3)
        self.assertIn("backup", note)


class GeocodingTests(SimpleTestCase):
    places = [{"label": "Boston, Massachusetts, US", "lat": 42.36, "lon": -71.06}]

    @patch("trips.services.geocoding.cache")
    def test_uses_the_backup_when_the_first_service_is_down(self, cache):
        cache.get.return_value = None
        with (
            patch("trips.services.geocoding._photon", side_effect=requests.ConnectionError),
            patch("trips.services.geocoding._open_meteo", return_value=self.places) as backup,
        ):
            self.assertEqual(geocoding.search("Boston"), self.places)
            backup.side_effect = requests.ConnectionError
            with self.assertRaises(ProviderError):
                geocoding.search("Boston")


class BacktrackTests(SimpleTestCase):
    @staticmethod
    def path(points):
        miles = [0.0]
        for a, b in pairwise(points):
            miles.append(miles[-1] + haversine(a, b))
        return RoutePath(points, miles, [m * 60 for m in miles])

    def test_through_route_does_not_backtrack(self):
        from trips.services.routing import _backtrack_share

        self.assertEqual(_backtrack_share(self.path([(32.0, 76.5), (31.8, 76.5), (31.6, 76.5)])), 0)

    def test_dead_end_detour_is_detected(self):
        from trips.services.routing import MAX_BACKTRACK, _backtrack_share

        spur = self.path([(32.0, 76.5), (31.8, 76.5), (31.8, 76.6), (31.8, 76.5), (31.6, 76.5)])
        self.assertGreater(_backtrack_share(spur), MAX_BACKTRACK)


class AvoidBoxTests(SimpleTestCase):
    def test_box_is_closed_and_under_valhalla_size_limit(self):
        from trips.services.routing import AVOID_HALF_MILES, _box

        ring = _box(43.0, -117.0, AVOID_HALF_MILES)
        self.assertEqual(ring[0], ring[-1])
        perimeter_km = sum(haversine(a, b) for a, b in pairwise(ring)) * 1.609344
        self.assertLess(perimeter_km, 10)

    @patch("trips.services.valhalla._post")
    def test_avoid_polygon_is_sent_as_lon_lat(self, post):
        post.side_effect = ProviderError("stop")
        with self.assertRaises(ProviderError):
            valhalla.fetch(
                [(43.0, -117.0), (41.0, -118.0)], 0, 1, avoid=[[(43.0, -117.1), (43.1, -117.1), (43.0, -117.1)]]
            )
        self.assertEqual(post.call_args[0][0]["exclude_polygons"][0][0], [-117.1, 43.0])


class ProviderCheckTests(SimpleTestCase):
    def test_reports_each_provider_without_raising(self):
        from trips.services import providers

        class Reply:
            ok, status_code = True, 200
            elapsed = timedelta(seconds=0.25)

        def down():
            raise requests.ConnectionError("no route to host")

        with patch.dict(providers.PROBES, {"valhalla": lambda: Reply(), "osrm": down, "open_meteo": lambda: Reply()}):
            report = providers.check()
        self.assertEqual(report["valhalla"], {"ok": True, "status": 200, "seconds": 0.25})
        self.assertEqual(report["osrm"], {"ok": False, "error": "ConnectionError"})


class RouterFallbackTests(SimpleTestCase):
    """get_routes prefers Valhalla's truck routes and only falls back to OSRM to reach three."""

    CHICAGO, DETROIT = (41.88, -87.63), (42.33, -83.05)

    def run_with(self, valhalla_result, osrm_result):
        from trips.services import routing

        def fake(fetch, *_):
            result = valhalla_result if fetch is valhalla.fetch else osrm_result
            if isinstance(result, Exception):
                raise result
            return result

        with patch.object(routing, "_three_routes", side_effect=fake):
            return routing.get_routes(self.CHICAGO, self.DETROIT, 20_000)

    def test_three_truck_routes_are_used_as_they_are(self):
        routes, note = self.run_with(["a", "b", "c"], ProviderError("unused"))
        self.assertEqual(routes, ["a", "b", "c"])
        self.assertNotIn("don't check truck", note)

    def test_osrm_fills_in_when_valhalla_finds_too_few(self):
        routes, note = self.run_with(["a"], ["x", "y", "z"])
        self.assertEqual(routes, ["x", "y", "z"])
        self.assertIn("don't check truck", note)

    def test_fewer_truck_routes_beat_fewer_car_routes(self):
        routes, note = self.run_with(["a", "b"], ["x"])
        self.assertEqual(routes, ["a", "b"])
        self.assertIn("Only two practical roads", note)

    def test_valhalla_down_uses_osrm(self):
        routes, _ = self.run_with(valhalla.Unavailable("down"), ["x", "y", "z"])
        self.assertEqual(routes, ["x", "y", "z"])

    def test_both_down_reports_the_error(self):
        with self.assertRaises(ProviderError):
            self.run_with(valhalla.Unavailable("down"), ProviderError("down too"))


class MetNorwayTests(SimpleTestCase):
    @staticmethod
    def entry(hour, wind_ms, temp_c, next_1=None, next_6=None):
        data = {"instant": {"details": {"wind_speed": wind_ms, "air_temperature": temp_c}}}
        if next_1 is not None:
            data["next_1_hours"] = {"details": {"precipitation_amount": next_1}}
        if next_6 is not None:
            data["next_6_hours"] = {"details": {"precipitation_amount": next_6}}
        stamp = datetime.fromtimestamp(hour * 3600, tz=UTC).isoformat()
        return {"time": stamp, "data": data}

    def test_converts_units_and_splits_rain_from_snow(self):
        from trips.services.met_norway import to_hourly

        series = [
            self.entry(100, 10.0, 5.0, next_1=2.54),
            self.entry(101, 20.0, -2.0, next_1=2.54),
            self.entry(102, 0, -2.0),
        ]
        hourly = to_hourly(series, 100, 102)
        self.assertAlmostEqual(hourly["wind"][0], 22.3694, places=3)  # 10 m/s in mph
        self.assertEqual(hourly["gust"], hourly["wind"])  # no gust value: sustained wind stands in
        self.assertAlmostEqual(hourly["rain"][1], 0.1)  # 2.54 mm warm, in the hour ending at 101
        self.assertAlmostEqual(hourly["snow"][2], 1.0)  # 2.54 mm cold, 10:1 as snow
        self.assertIsNone(hourly["rain"][0])  # nothing reported for the hour ending at 100

    def test_spreads_six_hour_totals_and_interpolates_wind(self):
        from trips.services.met_norway import to_hourly

        hourly = to_hourly([self.entry(200, 10.0, 5.0, next_6=6 * 2.54), self.entry(206, 16.0, 5.0)], 200, 206)
        self.assertAlmostEqual(hourly["rain"][3], 0.1)
        self.assertAlmostEqual(hourly["wind"][3], 13.0 * 2.23694, places=3)


class WeatherFallbackTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.delete("wx:open-meteo-limited")

    tearDown = setUp

    def test_rate_limit_switches_to_met_norway(self):
        from trips.services import weather

        backup = [{"wind": [5.0] * 4, "gust": [6.0] * 4, "rain": [0.0] * 4, "snow": [0.0] * 4}]
        with (
            patch("trips.services.weather._fetch", side_effect=weather.RateLimited("busy")) as primary,
            patch("trips.services.met_norway.fetch", return_value=backup) as fallback,
        ):
            first = weather._fetch_any([(41.0, -87.0)], 10, 13)
            weather._fetch_any([(41.0, -87.0)], 10, 13)
        self.assertEqual(first[0].wind, [5.0] * 4)
        self.assertEqual(primary.call_count, 1)  # remembered: the second call skips Open-Meteo
        self.assertEqual(fallback.call_count, 2)
