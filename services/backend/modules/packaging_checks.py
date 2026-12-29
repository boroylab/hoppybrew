"""What to say before a beer goes into bottles or kegs, and while it is there.

One place for the sentences about too much pressure, so the packaging sheet
(before the save), the save's own warnings and the conditioning page cannot
disagree. None of it is a reason to refuse: the brewer decides.

Every warning is one English sentence or two, or None for nothing to say. The
frontend lists them in ``lib/translateServer.ts``.

**Has it finished?** ``fermentation_warning`` goes by the gravity: still
falling over the last days, or clearly above the FG that was expected. With no
reading, or nothing to compare with, it says nothing. It never says that a
beer *has* finished: that is the brewer's two equal readings. That there is no
reading at all is ``NO_GRAVITY_WARNING``, said before the plain move into
conditioning and on the packaging sheet until its FG box is filled in. A
cider stopped with sorbate may be sweet, but only two equal readings say that
its yeast was not working any more: ``SORBATE_NEEDS_A_STILL_GRAVITY``.

Pure functions, no database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Container, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from modules.brewing_calculations import (
    co2_volumes_added_by_priming,
    co2_volumes_from_pressure,
    co2_volumes_from_priming,
)

# The most CO2 ordinary beer bottles are taken to be made for, in volumes. A
# plain crown-cap or swing-top bottle is made for what most beer holds, 2 to 3
# volumes, with some to spare; German wheat beer and Belgian ale at 3.5 to 4.5
# are sold in heavier glass for that reason. Makers seldom print a limit on
# the bottle, so this is a cautious round figure to warn from, not a promise
# that a bottle holds below it: old or scratched glass breaks sooner.
ORDINARY_BOTTLE_MAX_VOLUMES = 3.5
# Primed this much above the target, a figure was probably typed wrong. The
# same margin the conditioning page calls over-carbonated.
OVER_TARGET_VOLUMES = 0.3


# -- has it finished ---------------------------------------------------------

# A hydrometer is read to 0.001, and a floating one wanders about as much, so
# one point is noise and two are a fall.
FALLING_BY = 0.002
# A recipe's FG is a forecast and misses by a few points on a healthy beer.
# Four points above it are about two volumes of CO2 if they ferment in the
# bottle, which is a beer's whole carbonation again.
ABOVE_EXPECTED = 0.003
# "The same two or three days apart": what the latest reading is compared with
# is two days older where there is one, and never much more than three.
COMPARE_AFTER = timedelta(days=2)
COMPARE_WITHIN = timedelta(days=3)
# Readings are not taken on the hour.
_SLACK = timedelta(hours=6)
# Readings this close together count as one, by their median.
_TOGETHER = timedelta(hours=12)
# A last reading older than this says nothing about the beer now.
READING_TOO_OLD = timedelta(days=3)
# How far back the readings matter at all, from the newest one.
READINGS_NEEDED = READING_TOO_OLD + COMPARE_WITHIN + _SLACK


#: Before the move into conditioning, for a beer whose gravity is not recorded.
NO_GRAVITY_WARNING = (
    "No gravity is recorded for this batch, so it is not known whether "
    "fermentation has finished. If it has not, bottles can burst and a keg builds "
    "up pressure. Take two readings, two or three days apart: they should be the "
    "same."
)

#: For a cider whose yeast was stopped with sorbate while its gravity is above
#: dry, or not known, and no two readings show that it held still.
SORBATE_NEEDS_A_STILL_GRAVITY = (
    "Nothing shows that the gravity has held still, and sorbate does not stop a "
    "yeast that is still working: bottles can burst and a keg builds up pressure. "
    "Take two readings, two or three days apart: they should be the same."
)


@dataclass(frozen=True)
class GravityReading:
    """One gravity reading.

    ``device_id`` is the device that sent it, or the one in the fermenter that
    a reading typed in by hand was filed under: ``typed_in`` says which (#419).
    Without a device it was typed in too. ``removed_device``: the name of one
    that was deleted since (#336).
    """

    time: datetime
    gravity: float
    device_id: Optional[int] = None
    removed_device: Optional[str] = None
    typed_in: bool = False

    @property
    def device(self) -> Union[int, str, None]:
        return self.removed_device if self.device_id is None else self.device_id

    @property
    def by_hand(self) -> bool:
        return self.typed_in or self.device is None


# Whose readings a series holds: the fermenter's device, and whether by hand.
_Instrument = Tuple[Union[int, str, None], bool]


def _fall(series: Sequence[GravityReading], at: datetime) -> Optional[Tuple[float, float]]:
    """From and to, when one instrument's gravity is still going down."""
    latest = series[-1].time
    if at - latest > READING_TOO_OLD:
        return None
    before = [
        r for r in series if _TOGETHER <= latest - r.time <= COMPARE_WITHIN + _SLACK
    ]
    if not before:
        return None
    settled = [r for r in before if latest - r.time >= COMPARE_AFTER - _SLACK]
    reference = (settled[-1] if settled else before[0]).time
    start = median(
        r.gravity for r in before if timedelta(0) <= reference - r.time < _TOGETHER
    )
    end = median(r.gravity for r in series if latest - r.time < _TOGETHER)
    return (start, end) if round(start - end, 4) >= FALLING_BY else None


def _latest(by_instrument: Dict[_Instrument, List[GravityReading]]) -> GravityReading:
    """The reading that says what the gravity is: typed in before a device's.

    One typed in for a fermenter counts for that fermenter only; one without a
    fermenter is the whole batch's. Of several fermenters the highest counts:
    one may lag behind.
    """
    newest = max(series[-1].time for series in by_instrument.values())
    current = {
        instrument: series[-1]
        for instrument, series in by_instrument.items()
        if newest - series[-1].time <= READING_TOO_OLD
    }
    batch_wide = current.pop((None, True), None)
    by_fermenter = []
    for device in {device for device, _ in current}:
        by_hand = [r for r in (current.get((device, True)), batch_wide) if r is not None]
        by_fermenter.append(
            max(by_hand, key=lambda r: r.time) if by_hand else current[device, False]
        )
    return max(by_fermenter or [batch_wide], key=lambda r: r.gravity)


def _by_instrument(
    readings: Iterable[GravityReading],
) -> Dict[_Instrument, List[GravityReading]]:
    """Each instrument's readings in order of time.

    With one fermenter, a reading typed in without naming it is that one's too.
    """
    readings = sorted(readings, key=lambda r: r.time)
    fermenters = {r.device for r in readings if r.device is not None}
    only = fermenters.pop() if len(fermenters) == 1 else None
    by_instrument: Dict[_Instrument, List[GravityReading]] = {}
    for reading in readings:
        device = only if reading.device is None else reading.device
        by_instrument.setdefault((device, reading.by_hand), []).append(reading)
    return by_instrument


def _around_sweetening(
    readings: Sequence[GravityReading], sweetening: Any
) -> Tuple[List[GravityReading], List[GravityReading]]:
    """The readings before and after a cider was sweetened, which raises its gravity.

    The gravity before that its record holds is a reading too. Without a
    sweetening all of them are before it.
    """
    if sweetening is None:
        return list(readings), []
    done_at = sweetening.done_at
    before = [r for r in readings if done_at is not None and r.time < done_at]
    after = [r for r in readings if done_at is None or r.time >= done_at]
    if done_at is not None and sweetening.gravity_before is not None:
        before.append(GravityReading(done_at, sweetening.gravity_before))
    return before, after


def _held_still(readings: Sequence[GravityReading]) -> bool:
    """Whether an instrument's last reading is the same as one two days before it."""
    for series in _by_instrument(readings).values():
        latest = series[-1].time
        earlier = [r for r in series if latest - r.time >= COMPARE_AFTER - _SLACK]
        if not earlier:
            continue
        reference = earlier[-1].time
        start = median(r.gravity for r in earlier if reference - r.time < _TOGETHER)
        end = median(r.gravity for r in series if latest - r.time < _TOGETHER)
        if abs(round(start - end, 4)) < FALLING_BY:
            return True
    return False


def gravity_without_sweetener(
    readings: Sequence[GravityReading], sweetening: Any = None
) -> Optional[float]:
    """Where the drink's own sugar stands, or None when that is not known.

    The latest gravity; for a sweetened cider the one just before the sweetener
    went in, less what has fermented since. ``sweetening`` is a
    ``must.BackSweetening``.
    """
    before, after = _around_sweetening(readings, sweetening)
    if sweetening is None:
        return _latest(_by_instrument(before)).gravity if before else None
    gravity = sweetening.gravity_before
    if gravity is None:
        if not before:
            return None
        gravity = _latest(_by_instrument(before)).gravity
    if after:
        gravity -= sweetening.refermented_points(_latest(_by_instrument(after)).gravity)
    return gravity


def is_above_expected(gravity: Optional[float], expected_fg: Optional[float]) -> bool:
    """Whether a gravity is clearly above the FG that was expected."""
    if gravity is None or expected_fg is None:
        return False
    return round(gravity - expected_fg, 4) > ABOVE_EXPECTED


def fermentation_warning(
    readings: Sequence[GravityReading],
    expected_fg: Optional[float],
    at: datetime,
    measured_fg: Optional[float] = None,
    *,
    stopped: bool = False,
    sweetening: Any = None,
    taken_off: Container[Union[int, str]] = (),
) -> Optional[str]:
    """That the beer may not have finished fermenting, or None.

    ``readings`` are the batch's until ``at``, the moment it is packaged;
    ``measured_fg`` is the FG on the packaging record, read then. ``stopped``:
    a cider that was stabilised with sorbate. It may be sweet, but its gravity
    has to have held still. ``sweetening``: what a cider was sweetened with
    (``must.BackSweetening``); its own sugar is what counts. ``taken_off``: the
    devices that are off the batch while another is on it. Whether that one took
    their place or hangs in a second fermenter is not known, so a fall they saw
    still warns, and the warning says whose it is (#455).
    """
    readings = list(readings)
    if measured_fg is not None:
        readings.append(GravityReading(at, measured_fg))
    by_instrument = _by_instrument(readings)

    falls = {
        instrument: fall
        for instrument, series in by_instrument.items()
        if (fall := _fall(series, at))
    }
    if falls:
        start, end = max(falls.values(), key=lambda fall: fall[0] - fall[1])
        if all(device in taken_off and not by_hand for device, by_hand in falls):
            return (
                f"The gravity was still falling, from {start:.3f} to {end:.3f}, by a "
                "hydrometer that is no longer on this batch. If another one took its "
                "place and has shown the same gravity for two or three days, that one "
                "counts. If not, bottles can burst and a keg builds up pressure."
            )
        return (
            f"The gravity is still falling: from {start:.3f} to {end:.3f} in the last "
            "few days. If you package it now, bottles can burst and a keg builds up "
            "pressure. Wait until two readings, two or three days apart, are the same."
        )

    gravity = gravity_without_sweetener(readings, sweetening)
    if stopped:
        if gravity is None:
            if not by_instrument:
                return None  # Not measured at all has a warning of its own.
            # Known only since the sweetener raised it: it was no higher before.
            gravity = _latest(by_instrument).gravity
        still = any(map(_held_still, _around_sweetening(readings, sweetening)))
        if still or not is_above_expected(gravity, expected_fg):
            return None
        return SORBATE_NEEDS_A_STILL_GRAVITY
    if not is_above_expected(gravity, expected_fg):
        return None
    if sweetening is not None:
        return (
            f"The gravity was {gravity:.3f} before this was sweetened, and about "
            f"{expected_fg:.3f} was expected. If fermentation has not finished, bottles "
            "can burst and a keg builds up pressure. Make sure that two readings, two or "
            "three days apart, are the same."
        )
    last = _latest(by_instrument)
    age = at - last.time
    if age > READING_TOO_OLD:
        return (
            f"The last gravity reading is {age.days} days old. It was "
            f"{last.gravity:.3f}, and about {expected_fg:.3f} was expected. Measure "
            "again first: if fermentation has not finished, bottles can burst and a "
            "keg builds up pressure."
        )
    return (
        f"The gravity is {last.gravity:.3f}, and about {expected_fg:.3f} was expected. "
        "If fermentation has not finished, bottles can burst and a keg builds up "
        "pressure. Make sure that two readings, two or three days apart, are the same."
    )


# -- too much CO2 ------------------------------------------------------------


def recorded_co2_volumes(record: Any, start: Any = None) -> Optional[float]:
    """The CO2 a packaging record works out to, or None when it cannot say.

    ``record`` is a batch or a packaging request: both name the columns alike.
    ``start`` (``carbonation_estimate.StartingCo2``) stands in for a fermenter
    pressure that is not on it; without either the beer had an airlock. The
    CO2 the brewer entered for the beer itself (a batch's
    ``packaged_co2_volumes``) comes before what its temperature says.
    Never 0 for a missing input, an unknown method, or a value the calculators
    would refuse (rows from before the request schema checked them).
    """
    try:
        if record.carbonation_method == "priming":
            own = getattr(record, "packaged_co2_volumes", None)
            if own is not None:
                sugar = (record.packaged_volume_l, record.priming_sugar_g, record.priming_sugar_type)
                return None if None in sugar else own + co2_volumes_added_by_priming(*sugar)
            inputs = (
                record.packaged_volume_l,
                record.priming_sugar_g,
                record.priming_temp_c,
                record.priming_sugar_type,
            )
            if None in inputs:
                return None
            pressure = record.priming_pressure_psi
            if pressure is None:
                pressure = 0 if start is None else start.pressure_psi
            return co2_volumes_from_priming(*inputs, pressure)
        if record.carbonation_method == "forced":
            inputs = (record.carb_pressure_psi, record.carb_temp_c)
            return None if None in inputs else co2_volumes_from_pressure(*inputs)
    except (ValueError, TypeError):
        return None
    return None


def goes_into_bottles(record: Any) -> bool:
    """Whether some of it is bottled; not said yet counts as bottles."""
    return getattr(record, "package_type", None) != "keg"


def lacks_only_the_temperature(record: Any) -> bool:
    """Primed, and all but the beer's warmest temperature is filled in."""
    return (
        record.carbonation_method == "priming"
        and record.priming_temp_c is None
        and None
        not in (record.packaged_volume_l, record.priming_sugar_g, record.priming_sugar_type)
    )


def lacks_how_it_fermented(record: Any) -> bool:
    """Primed, and how warm or under what pressure is not filled in."""
    return record.carbonation_method == "priming" and None in (
        record.priming_temp_c,
        record.priming_pressure_psi,
    )


def too_much_for_bottles(co2_volumes: float) -> Optional[str]:
    """What ordinary bottles do not hold, in words; None when they do."""
    if co2_volumes <= ORDINARY_BOTTLE_MAX_VOLUMES:
        return None
    return (
        f"This comes to about {co2_volumes:.1f} volumes of CO2. Ordinary beer "
        f"bottles are made for about {ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, "
        "and above that they can burst. Check what your bottles are made for."
    )


def carbonation_warning(record: Any, start: Any = None) -> Optional[str]:
    """Too much CO2 for the bottles, or primed well past the target.

    ``record`` is a batch or a packaging request. ``start`` is what the beer
    is estimated to hold already (``carbonation_estimate.StartingCo2``), for a
    record that lacks the temperature or the pressure: the sugar is known then,
    and the sentence says so when it leans on a temperature nobody filled in.
    """
    co2_volumes = recorded_co2_volumes(record, start)
    estimated = co2_volumes is None and start is not None
    if estimated and lacks_only_the_temperature(record):
        try:
            co2_volumes = start.volumes + co2_volumes_added_by_priming(
                record.packaged_volume_l,
                record.priming_sugar_g,
                record.priming_sugar_type,
            )
        except (ValueError, TypeError):
            return None
    if co2_volumes is None:
        return None
    too_much = goes_into_bottles(record) and co2_volumes > ORDINARY_BOTTLE_MAX_VOLUMES
    if too_much and estimated:
        return (
            "The warmest temperature is not filled in. If the beer was "
            f"{round(start.temperature_c, 1):g} °C, this comes to about "
            f"{co2_volumes:.1f} volumes of CO2. Ordinary beer bottles are made for "
            f"about {ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, and above that they "
            "can burst. Check what your bottles are made for."
        )
    if too_much:
        return too_much_for_bottles(co2_volumes)
    target = record.target_co2_volumes
    if (
        record.carbonation_method == "priming"
        and target is not None
        and co2_volumes > target + OVER_TARGET_VOLUMES
    ):
        if estimated:
            return (
                "The warmest temperature is not filled in. If the beer was "
                f"{round(start.temperature_c, 1):g} °C, this comes to about "
                f"{co2_volumes:.1f} volumes of CO2, well above your target of "
                f"{target:.1f}. Check the sugar and the volume, and fill in the "
                "temperature."
            )
        return (
            f"This comes to about {co2_volumes:.1f} volumes of CO2, well above your "
            f"target of {target:.1f}. Check the sugar, the volume and the temperature."
        )
    return None


def sugar_left_in_bottles_warning(gravity: float, expected_fg: float) -> str:
    """For bottles of a cider that stopped early, with a yeast nobody stopped."""
    return (
        f"The gravity was {gravity:.3f} when this was bottled, and about "
        f"{expected_fg:.3f} was expected. The yeast can start again on the sugar that is "
        "left, and the bottles can burst. Keep them cold: the cold stops the yeast."
    )


def bottles_in_storage_warning(
    record: Any, co2_volumes: Optional[float]
) -> Optional[str]:
    """The same limit for beer that is in the bottles already."""
    if (
        co2_volumes is None
        or not goes_into_bottles(record)
        or co2_volumes <= ORDINARY_BOTTLE_MAX_VOLUMES
    ):
        return None
    return (
        f"The recorded sugar takes these bottles to about {co2_volumes:.1f} volumes "
        f"of CO2. Ordinary beer bottles are made for about "
        f"{ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, and above that they can burst. "
        "If yours are not made for more, chill them now: the cold stops the yeast."
    )
