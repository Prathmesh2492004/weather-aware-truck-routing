"""Weather risk classification, straight from the assessment's rule table.

Bands are read as "lower bound inclusive" wherever the table repeats a number
(e.g. rain 0.10-0.25 / 0.25-0.50 -> 0.25 is High). The No Travel column for
rain and snow is written as a strict ">", so 1.00 in/hr of rain is still Severe.
"""
from dataclasses import dataclass, field
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def slug(self):
        return self.name.lower()

    @property
    def label(self):
        return self.name.replace("_", " ").title()


def wind_level(mph):
    if mph >= 55:
        return Risk.NO_TRAVEL
    if mph >= 45:
        return Risk.SEVERE
    if mph >= 35:
        return Risk.HIGH
    if mph >= 25:
        return Risk.MODERATE
    return Risk.LOW


def rain_level(in_per_hr):
    if in_per_hr > 1.0:
        return Risk.NO_TRAVEL
    if in_per_hr >= 0.5:
        return Risk.SEVERE
    if in_per_hr >= 0.25:
        return Risk.HIGH
    if in_per_hr >= 0.10:
        return Risk.MODERATE
    return Risk.LOW


def snow_level(in_per_hr):
    if in_per_hr > 3.0:
        return Risk.NO_TRAVEL
    if in_per_hr >= 2.0:
        return Risk.SEVERE
    if in_per_hr >= 1.0:
        return Risk.HIGH
    if in_per_hr >= 0.5:
        return Risk.MODERATE
    return Risk.LOW


def apply_load_rules(wind_mph, load_lb, level):
    """Heavier trucks get bumped up in strong wind (the table's load rules)."""
    if wind_mph >= 55:
        return Risk.NO_TRAVEL
    if wind_mph >= 45 and load_lb > 30_000:
        return Risk.NO_TRAVEL
    if wind_mph >= 35 and load_lb > 40_000:
        return max(level, Risk.SEVERE)
    return level


@dataclass
class Assessment:
    level: Risk
    wind: Risk
    rain: Risk
    snow: Risk
    reasons: list = field(default_factory=list)


def assess(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    wind = apply_load_rules(wind_mph, load_lb, wind_level(wind_mph))
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)
    level = max(wind, rain, snow)

    reasons = []
    if level > Risk.LOW:
        if wind == level:
            note = f"wind {wind_mph:.0f} mph"
            if wind != wind_level(wind_mph):
                note += f" with {load_lb:,.0f} lb load"
            reasons.append(note)
        if rain == level:
            reasons.append(f"rain {rain_in_hr:.2f} in/hr")
        if snow == level:
            reasons.append(f"snow {snow_in_hr:.1f} in/hr")
    return Assessment(level=level, wind=wind, rain=rain, snow=snow, reasons=reasons)
