"""Which readings count, and with which of their values: the one place that decides.

A hydrometer sends whatever it has: gravity 0, 8.5 or -1.2, and -127 or 85 °C
when its thermometer fails (#312). A date typed by hand can be mistyped (#313).
All of it is kept, but the chart, every "latest" figure and the advice worked
out from it ask here first:

- a **gravity** or **temperature** no drink in a fermenter can have is no value;
- nor is the gravity of a device lying flat, which was not floating. Its
  temperature is not the beer's either (``beer_temperature``): shown, but no
  advice is worked out from it (#436);
- a reading **dated in the future** does not count until then.

What the brewer hid (``excluded``) is a flag of the reading's own and stays the
caller's business. No imports from the app: the schemas use this too.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any, Iterable, List, Optional

#: What a wort, a must or a finished drink can have. Below 0.97 there would be
#: more alcohol in it than any yeast makes; 1.2 is where typing one in ends too.
POSSIBLE_GRAVITY = (0.97, 1.2)
#: Generous at both ends: a sensor left in the sun or in a freezer is wrong
#: about the beer, but it works. A thermometer that fails sends -127 or 85.
POSSIBLE_TEMPERATURE_C = (-20.0, 60.0)
#: An iSpindel floats tilted; beyond this it lies flat (out of the liquid, on
#: a bench, being charged), and its polynomial makes a gravity no wort has.
FLAT_ANGLE_DEGREES = 80.0
#: A phone's clock can run a little ahead of the server's: "now" is not the future.
CLOCKS_DIFFER = timedelta(minutes=10)
#: No wort is stronger, in degrees Plato.
_STRONGEST_PLATO = 45.0
_PLATO_UNITS = frozenset({"plato", "brix"})


def _within(value: Any, bounds: tuple) -> bool:
    return bounds[0] <= value <= bounds[1]


def possible_gravity(value: Optional[float]) -> Optional[float]:
    """The gravity, or None for one that cannot be right."""
    return value if value is not None and _within(value, POSSIBLE_GRAVITY) else None


def possible_temperature(value: Optional[float]) -> Optional[float]:
    """The temperature in °C, or None for one that cannot be right."""
    return value if value is not None and _within(value, POSSIBLE_TEMPERATURE_C) else None


def is_flat(raw: Any) -> bool:
    """Lying flat, by the tilt the device sent: its gravity is noise."""
    try:
        return float(raw["angle"]) > FLAT_ANGLE_DEGREES
    except (KeyError, TypeError, ValueError):
        return False


def usable_gravity(reading: Any) -> Optional[float]:
    """The gravity of a reading that may be charted, or called the latest."""
    return None if is_flat(reading.raw) else possible_gravity(reading.gravity)


def beer_temperature(reading: Any) -> Optional[float]:
    """The temperature of a reading that was taken in the beer."""
    return None if is_flat(reading.raw) else possible_temperature(reading.temperature)


def removed_device(reading: Any) -> Optional[str]:
    """The name of the deleted device a reading belonged to, or None.

    Without this its readings would pass for ones typed in by hand (#336).
    ``raw.removed_device`` is written when the device is deleted; one deleted
    before that is known by the name it sent itself.
    """
    if reading.device_id is not None:
        return None
    raw = reading.raw if isinstance(reading.raw, dict) else {}
    if raw.get("removed_device"):
        return str(raw["removed_device"])
    return str(raw.get("device_name") or "Device") if reading.source == "device" else None


def impossible_values(gravity: Optional[float], temperature: Optional[float]) -> List[str]:
    """Which of the two are there but cannot be right."""
    found = []
    if gravity is not None and possible_gravity(gravity) is None:
        found.append("gravity")
    if temperature is not None and possible_temperature(temperature) is None:
        found.append("temperature")
    return found


def looks_like_plato(reading: Any, unit_now: Optional[str]) -> bool:
    """A device set to send SG, and a gravity that would fit degrees Plato.

    Only good for a hint: nothing is converted on the strength of it (see
    ``modules/unit_conversions``). ``unit_now`` is what the device is set to
    today; once that is Plato there is nothing left to check.
    """
    raw = reading.raw if isinstance(reading.raw, dict) else {}
    units = {str(unit or "").strip().lower() for unit in (raw.get("gravity_unit"), unit_now)}
    return (
        reading.gravity is not None
        and POSSIBLE_GRAVITY[1] < reading.gravity <= _STRONGEST_PLATO
        and not raw.get("calibrated")
        and not units & _PLATO_UNITS
    )


def sent_in_plato(readings: Iterable[Any]) -> Optional[bool]:
    """Whether the first gravities one device sent of a batch fit Plato, or SG.

    A wort is far above 1.2 degrees Plato, and no wort is above 1.2 in SG. Good
    for a hint, and for leaving a batch alone that was sent in another unit
    than the device has now; never to convert by itself. ``readings`` in order
    of time. None: they do not say.
    """
    first: List[float] = []
    for reading in readings:
        raw = reading.raw if isinstance(reading.raw, dict) else {}
        value = raw.get("gravity_received")
        if is_flat(raw) or not isinstance(value, (int, float)):
            continue
        if POSSIBLE_GRAVITY[0] <= value <= _STRONGEST_PLATO:
            first.append(value)
        if len(first) == 3:
            break
    return median(first) > POSSIBLE_GRAVITY[1] if first else None


def counted_until(now: Optional[datetime] = None) -> datetime:
    """The last moment a reading can be dated and still count."""
    now = now or datetime.now(timezone.utc)
    return (now if now.tzinfo else now.replace(tzinfo=timezone.utc)) + CLOCKS_DIFFER


def in_future(when: datetime, now: Optional[datetime] = None) -> bool:
    """Dated later than now, so it says nothing about the beer yet."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when > counted_until(now)
