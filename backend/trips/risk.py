"""Weather risk rules from the brief. Pure functions: no I/O, no framework.

The brief writes wind bands in whole mph ("25-34", "35-44"), so readings are rounded to the
precision people see (see round_reading) before they are classified. The level shown can then
never disagree with the number next to it.
"""

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


WIND_BANDS = (25.0, 35.0, 45.0, 55.0)  # mph; >= 55 is No Travel
RAIN_BANDS = (0.10, 0.25, 0.50, 1.00)  # in/hr; > 1.00 is No Travel
SNOW_BANDS = (0.5, 1.0, 2.0, 3.0)  # in/hr; > 3.0 is No Travel

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000


def round_reading(wind_mph, rain_in, snow_in):
    return round(wind_mph), round(rain_in, 2), round(snow_in, 1)


def _classify(value, bands, top_inclusive):
    """Number of band starts reached. The last one counts at equality only if top_inclusive."""
    level = sum(value >= start for start in bands[:3])
    if value > bands[3] or (top_inclusive and value == bands[3]):
        level = 4
    return Risk(level)


def wind_risk(mph, load_lb):
    level = _classify(mph, WIND_BANDS, top_inclusive=True)
    if level == Risk.SEVERE and load_lb > HEAVY_LOAD_LB:
        return Risk.NO_TRAVEL
    if level == Risk.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return Risk.SEVERE
    return level


def rain_risk(inches_per_hour):
    return _classify(inches_per_hour, RAIN_BANDS, top_inclusive=False)


def snow_risk(inches_per_hour):
    return _classify(inches_per_hour, SNOW_BANDS, top_inclusive=False)


@dataclass(frozen=True)
class Assessment:
    wind: Risk
    rain: Risk
    snow: Risk
    load_adjusted: bool

    @property
    def overall(self):
        """A checkpoint is as risky as its worst condition."""
        return max(self.wind, self.rain, self.snow)


def assess(wind_mph, rain_in, snow_in, load_lb):
    wind = wind_risk(wind_mph, load_lb)
    return Assessment(
        wind=wind,
        rain=rain_risk(rain_in),
        snow=snow_risk(snow_in),
        load_adjusted=wind != wind_risk(wind_mph, 0),
    )


def severity(value, bands, level):
    """Risk as a continuous 0-5 number for the heatmap: whole part is the level, the fraction
    is how far the value sits inside its band. Keeps map colours consistent with the rules."""
    starts = (0.0, *bands)
    ends = (*bands, bands[3] * 1.5)
    band = int(_classify(value, bands, top_inclusive=True))
    fraction = (value - starts[band]) / (ends[band] - starts[band])
    return int(level) + min(max(fraction, 0.0), 0.99)
