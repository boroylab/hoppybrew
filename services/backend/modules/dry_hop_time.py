"""Is the time of an addition in days or in minutes? (#222, #316)

``time`` of a hop is minutes, except for a dry hop, where it is days: the recipe
editor asks for days and Brewfather sends days. BeerXML gives every time in
minutes. Rows and files that mix the two exist: HoppyBrew up to 2.17.0 imported
and exported BeerXML without converting. This is the one place that tells them
apart. ``lib/hopTime.ts`` in the frontend has the same rule for a stored row.

A misc is always kept in minutes, in the fermenter too, as Brewfather's import
stores it. Only the text beside a number can say it is days: a bare 7 at
Secondary may be either and stays what it is. ``lib/additionTime.ts`` is the
frontend's half.
"""

from __future__ import annotations

import re
from typing import Any, Optional

MINUTES_PER_DAY = 1440

#: A stored number above this is minutes: nobody dry hops for more than a year.
MOST_DAYS_STORED = 365
#: In a BeerXML file, a number from here on is minutes, as the format says. An
#: hour is the shortest dry hop there is; below it, it is days in a file from an
#: older HoppyBrew.
FEWEST_MINUTES_IN_BEERXML = 60

_SHOWN = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(min|h|day|week)", re.IGNORECASE)
_SHOWN_MINUTES = {"min": 1, "h": 60, "day": MINUTES_PER_DAY, "week": 7 * MINUTES_PER_DAY}


def is_dry_hop(use: Optional[str]) -> bool:
    return "dry" in (use or "").lower()


_FERMENTER = re.compile(r"\s*(primary|secondary|tertiary|ferment|must|stabili[sz]e)", re.IGNORECASE)


def is_fermenter_use(use: Optional[str]) -> bool:
    """Whether a misc with this use stays in the fermenter, for days."""
    return _FERMENTER.match(use or "") is not None


def _shown_minutes(display_time: Optional[str]) -> Optional[float]:
    shown = _SHOWN.match(display_time or "")
    if shown is None:
        return None
    return float(shown.group(1).replace(",", ".")) * _SHOWN_MINUTES[shown.group(2).lower()]


def _alike(minutes: float, shown: float) -> bool:
    # Wide, as the text is rounded; days and minutes are 1440 times apart.
    return abs(minutes - shown) <= 0.25 * shown


def dry_hop_days(
    time: Any, display_time: Optional[str] = None, *, beerxml: bool = False
) -> Optional[float]:
    """The days in ``time`` of a dry hop, whichever of the two it is in.

    The text beside it ("3 days") decides when it says the same length in one
    of them. Without it, the size of the number does.
    """
    if time is None:
        return None
    time = float(time)
    minutes = _shown_minutes(display_time)
    if minutes is not None and time > 0:
        if _alike(time * MINUTES_PER_DAY, minutes):
            return time
        if _alike(time, minutes):
            return round(time / MINUTES_PER_DAY, 4)
    in_minutes = time >= FEWEST_MINUTES_IN_BEERXML if beerxml else time > MOST_DAYS_STORED
    return round(time / MINUTES_PER_DAY, 4) if in_minutes else time


def hop_time(row: Any) -> Optional[float]:
    """The ``time`` of a stored hop: days for a dry hop, minutes for another."""
    if is_dry_hop(row.use):
        return dry_hop_days(row.time, getattr(row, "display_time", None))
    return row.time


def addition_minutes(time: Any, display_time: Optional[str] = None) -> Optional[float]:
    """The minutes of a misc. A 7 beside the text "7 days" is those days."""
    if time is None:
        return None
    time = float(time)
    minutes = _shown_minutes(display_time)
    if minutes is not None and time > 0 and _alike(time * MINUTES_PER_DAY, minutes):
        return round(time * MINUTES_PER_DAY, 2)
    return time


def days_text(days: float) -> str:
    if 0 < days < 1:
        hours = round(days * 24, 1)
        return f"{hours:g} hour" if hours == 1 else f"{hours:g} hours"
    return f"{days:g} day" if days == 1 else f"{days:g} days"
