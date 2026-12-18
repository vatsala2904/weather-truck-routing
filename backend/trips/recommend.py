"""Route ranking, in the brief's order: Severe miles, High miles, average risk, travel time."""

from .risk import Risk

# Average risk is compared at one decimal (on the 0-5 scale). Smaller gaps come from a single
# checkpoint's rounding and shouldn't send a driver on a much longer trip.
AVERAGE_RISK_DECIMALS = 1


def summarise(checkpoints, total_miles):
    """Give each checkpoint the stretch of road nearest to it, then total the miles per level."""
    miles_by_level = dict.fromkeys(Risk, 0.0)
    weighted = 0.0
    for i, point in enumerate(checkpoints):
        start = 0.0 if i == 0 else (checkpoints[i - 1]["mile"] + point["mile"]) / 2
        end = total_miles if i == len(checkpoints) - 1 else (point["mile"] + checkpoints[i + 1]["mile"]) / 2
        miles_by_level[point["level"]] += end - start
        weighted += (end - start) * point["level"]
    return {
        "miles_by_level": miles_by_level,
        "average_risk": weighted / total_miles if total_miles else 0.0,
        "worst_level": max(point["level"] for point in checkpoints),
    }


def rank_key(summary):
    """Lower is better.

    No Travel takes precedence, then the assessment's order. Average risk is compared at one
    decimal, so a trivial difference doesn't outweigh hours of driving.
    """
    miles = summary["miles_by_level"]
    return (
        miles[Risk.NO_TRAVEL],
        miles[Risk.SEVERE],
        miles[Risk.HIGH],
        round(summary["average_risk"], AVERAGE_RISK_DECIMALS),
        summary["duration_s"],
    )


CRITERIA = ("No Travel miles", "Severe miles", "High-risk miles", "average risk", "travel time")


def recommend(routes):
    """Return (ordered routes, recommended route or None, plain-English reason)."""
    ordered = sorted(routes, key=lambda r: rank_key(r["summary"]))
    best = ordered[0]
    if best["summary"]["worst_level"] == Risk.NO_TRAVEL:
        return (
            ordered,
            None,
            "Every route has a No Travel stretch at the time you would reach it. Choose another departure time.",
        )
    if len(ordered) == 1:
        return ordered, best, "Only one route is available."
    return ordered, best, _explain(best, ordered[1], ordered)


def _explain(best, runner_up, routes):
    ours, theirs = rank_key(best["summary"]), rank_key(runner_up["summary"])
    decided_by = next((i for i, name in enumerate(CRITERIA) if ours[i] != theirs[i]), None)
    if decided_by is None:
        return "Equal to the next-best route on every measure."
    if CRITERIA[decided_by] == "travel time":
        faster_by = _gap(theirs[-1] - ours[-1])
        return f"Weather risk is about the same as the next-best route, and this one is {faster_by} faster."
    ours_display = f"{ours[decided_by]:.6g}" if ours[decided_by] else "no"
    reason = f"It has {ours_display} {CRITERIA[decided_by]}; the next-best route has {theirs[decided_by]:.6g}."
    if CRITERIA[decided_by] == "average risk":
        reason = "It has a lower distance-weighted average risk than the next-best route."
    extra = best["summary"]["duration_s"] - min(r["summary"]["duration_s"] for r in routes)
    return (
        f"{reason} It takes {_gap(extra)} longer than the fastest option."
        if extra >= 60
        else f"{reason} It's also the fastest."
    )


def _gap(seconds):
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
