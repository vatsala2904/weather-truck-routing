from django.test import SimpleTestCase

from trips.recommend import recommend, summarise
from trips.risk import Risk


def route(id, hours=10, average=0.0, **miles):
    levels = {level: float(miles.get(level.name.lower(), 0)) for level in Risk}
    worst = max((level for level, m in levels.items() if m), default=Risk.LOW)
    return {
        "id": id,
        "summary": {
            "miles_by_level": levels,
            "average_risk": average,
            "worst_level": worst,
            "duration_s": hours * 3600,
        },
    }


class RecommendTests(SimpleTestCase):
    def best(self, *routes):
        return recommend(list(routes))[1]

    def test_severe_miles_beat_everything_below_them(self):
        _, best, reason = recommend([route(1, hours=8, severe=20), route(2, hours=14, high=200, average=1.5)])
        self.assertEqual(best["id"], 2)
        self.assertEqual(
            reason,
            "It has no Severe miles; the next-best route has 20. It takes 6 h 0 min longer than the fastest option.",
        )

    def test_high_miles_break_a_severe_tie(self):
        self.assertEqual(self.best(route(1, hours=8, high=50), route(2, hours=9, high=10))["id"], 2)

    def test_average_risk_comes_before_time(self):
        self.assertEqual(self.best(route(1, hours=8, average=0.9), route(2, hours=9, average=0.3))["id"], 2)

    def test_trivial_average_risk_difference_falls_through_to_time(self):
        self.assertEqual(self.best(route(1, hours=8, average=1.003), route(2, hours=18, average=1.001))["id"], 1)

    def test_clear_average_risk_difference_beats_time(self):
        self.assertEqual(self.best(route(1, hours=8, average=1.4), route(2, hours=12, average=1.0))["id"], 2)

    def test_no_travel_ranks_below_severe(self):
        self.assertEqual(self.best(route(1, hours=5, no_travel=0.2), route(2, hours=20, severe=300))["id"], 2)

    def test_recommends_nothing_when_every_route_is_no_travel(self):
        ordered, best, reason = recommend([route(1, no_travel=30), route(2, no_travel=10)])
        self.assertIsNone(best)
        self.assertEqual(ordered[0]["id"], 2)
        self.assertIn("No Travel", reason)


class SummariseTests(SimpleTestCase):
    def test_each_checkpoint_covers_the_road_nearest_to_it(self):
        points = [{"mile": 0, "level": Risk.LOW}, {"mile": 50, "level": Risk.SEVERE}, {"mile": 80, "level": Risk.LOW}]
        summary = summarise(points, 80)
        self.assertEqual(summary["miles_by_level"][Risk.SEVERE], 40)  # mile 25 to mile 65
        self.assertEqual(sum(summary["miles_by_level"].values()), 80)
        self.assertEqual(summary["average_risk"], 40 * 3 / 80)
