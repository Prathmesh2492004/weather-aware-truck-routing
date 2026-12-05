"""Turns a routed polyline into a truck timeline.

OSRM's public server only has a car profile, so two adjustments are made:

* every segment is slowed to at most TRUCK_MAX_MPH, and
* optional FMCSA hours-of-service breaks: 30 min after 8 h of driving and a
  10 h reset after 11 h of driving.

The result answers "when does the truck reach mile X" for checkpoints, the
map's truck marker and the forecast slider.
"""
from bisect import bisect_right
from dataclasses import dataclass, field

SHORT_BREAK_AFTER_H = 8
SHORT_BREAK_H = 0.5
DRIVE_LIMIT_H = 11
RESET_H = 10


@dataclass
class Timeline:
    miles: list            # cumulative miles at each vertex
    arrive: list           # hours after departure when the truck reaches vertex i
    depart: list           # same, after any break taken at vertex i
    drive_hours: float
    stops: list = field(default_factory=list)

    @property
    def total_hours(self):
        return self.depart[-1]

    def hours_at_mile(self, mile):
        if mile <= 0:
            return self.depart[0]
        if mile >= self.miles[-1]:
            return self.arrive[-1]
        i = bisect_right(self.miles, mile) - 1
        span = self.miles[i + 1] - self.miles[i]
        t = 0.0 if span == 0 else (mile - self.miles[i]) / span
        return self.depart[i] + (self.arrive[i + 1] - self.depart[i]) * t


def build_timeline(cum_miles, segment_seconds, max_mph, include_breaks=True):
    """`segment_seconds[i]` is OSRM's travel time from vertex i to i+1."""
    n = len(cum_miles)
    arrive = [0.0] * n
    depart = [0.0] * n
    stops = []

    clock = 0.0
    driving_total = 0.0
    since_break = 0.0
    since_reset = 0.0

    for i in range(n - 1):
        miles = cum_miles[i + 1] - cum_miles[i]
        hours = segment_seconds[i] / 3600.0
        if max_mph and miles > 0:
            hours = max(hours, miles / max_mph)

        clock += hours
        driving_total += hours
        since_break += hours
        since_reset += hours
        arrive[i + 1] = clock

        is_last = i + 1 == n - 1
        if include_breaks and not is_last:
            if since_reset >= DRIVE_LIMIT_H:
                stops.append(_stop("rest", cum_miles[i + 1], clock, RESET_H, i + 1))
                clock += RESET_H
                since_reset = since_break = 0.0
            elif since_break >= SHORT_BREAK_AFTER_H:
                stops.append(_stop("break", cum_miles[i + 1], clock, SHORT_BREAK_H, i + 1))
                clock += SHORT_BREAK_H
                since_break = 0.0
        depart[i + 1] = clock

    return Timeline(miles=list(cum_miles), arrive=arrive, depart=depart, drive_hours=driving_total, stops=stops)


def _stop(kind, mile, start_h, duration_h, index):
    return {"type": kind, "mile": mile, "start_hours": start_h, "duration_hours": duration_h, "index": index}
