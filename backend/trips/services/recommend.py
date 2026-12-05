"""Scoring a route and choosing the recommended one.

Order of preference (from the assessment):
  1. fewest Severe miles  2. fewest High miles  3. lowest average risk
  4. shortest travel time
Any route that crosses a No Travel checkpoint is ranked behind every route
that doesn't, and No Travel miles also count towards Severe miles.
"""
from dataclasses import dataclass

from .risk import Risk

MILE_PRECISION = 1     # ignore sub-0.1 mile differences when comparing
RISK_PRECISION = 2


@dataclass
class RouteScore:
    miles_by_level: dict
    unknown_miles: float
    average_risk: float
    worst: Risk
    hours: float

    @property
    def no_travel_miles(self):
        return self.miles_by_level[Risk.NO_TRAVEL]

    @property
    def severe_miles(self):
        return self.miles_by_level[Risk.SEVERE] + self.miles_by_level[Risk.NO_TRAVEL]

    @property
    def high_miles(self):
        return self.miles_by_level[Risk.HIGH]

    def sort_key(self):
        return (
            self.no_travel_miles > 0,
            round(self.severe_miles, MILE_PRECISION),
            round(self.high_miles, MILE_PRECISION),
            round(self.average_risk, RISK_PRECISION),
            self.hours,
        )


def score_route(checkpoints, total_hours):
    """`checkpoints` are dicts with `level` (Risk or None) and `covers_miles`."""
    miles = {level: 0.0 for level in Risk}
    unknown = 0.0
    weighted = 0.0
    worst = Risk.LOW
    for cp in checkpoints:
        span = cp["covers_miles"]
        level = cp["level"]
        if level is None:
            unknown += span
            continue
        miles[level] += span
        weighted += int(level) * span
        worst = max(worst, level)
    known = sum(miles.values())
    return RouteScore(
        miles_by_level=miles,
        unknown_miles=unknown,
        average_risk=weighted / known if known else 0.0,
        worst=worst,
        hours=total_hours,
    )


def rank(scores):
    """Indices of `scores`, best first."""
    return sorted(range(len(scores)), key=lambda i: scores[i].sort_key())


def explain(best, runner_up, names):
    """Plain-English reason the top route beat the next one."""
    if runner_up is None:
        return "Only one route was found."
    a, b = best, runner_up
    other = names[1]

    if b.no_travel_miles > 0 and a.no_travel_miles == 0:
        return f"{other} crosses {b.no_travel_miles:.0f} mi of No Travel conditions; this route avoids them."
    if a.no_travel_miles > 0:
        return "Every route crosses No Travel conditions. Consider delaying departure."
    if round(a.severe_miles, 1) != round(b.severe_miles, 1):
        return f"Fewest Severe miles: {a.severe_miles:.0f} vs {b.severe_miles:.0f} on {other}."
    if round(a.high_miles, 1) != round(b.high_miles, 1):
        return f"Same Severe exposure, fewer High miles: {a.high_miles:.0f} vs {b.high_miles:.0f} on {other}."
    if round(a.average_risk, 2) != round(b.average_risk, 2):
        return (
            f"Same Severe and High miles, lower average risk: "
            f"{a.average_risk:.2f} vs {b.average_risk:.2f} on {other}."
        )
    diff_min = (b.hours - a.hours) * 60
    if diff_min >= 1:
        return f"Weather risk is the same on both, and this route is {_fmt_minutes(diff_min)} faster than {other}."
    return f"Weather risk and travel time are effectively the same as {other}."


def _fmt_minutes(minutes):
    minutes = round(minutes)
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d} min"
