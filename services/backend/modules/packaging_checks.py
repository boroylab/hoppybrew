"""What to say before a beer goes into bottles or kegs, and while it is there.

One place for the sentences about too much pressure, so the packaging sheet
(before the save), the save's own warnings and the conditioning page cannot
disagree. None of it is a reason to refuse: the brewer decides.

Every warning is one English sentence or two, or None for nothing to say. The
frontend lists them in ``lib/translateServer.ts``.

**Has it finished?** ``fermentation_state`` is the one answer, for the sentence
on the fermentation page and for every warning. It goes by the gravity: still
falling over the last days, clearly above the FG that was expected, or neither.

Two equal readings say that the yeast has *stopped*, not that it is *done*. A
beer that stands still well above its expected FG may be stuck: the yeast can
start again in the bottle, on sugar that comes on top of the priming sugar. So
equal readings never take that warning away (``STOPPED_HIGH``). A brewer who
knows that the FG is right (a warm mash, a yeast that leaves a lot, a beer
without alcohol) says so once, and it is kept with the batch
(``modules/final_gravity.py``); milk sugar is in the expected FG already.

What is left is turned into CO2 (``co2_volumes_from_gravity_drop``) and counted
with the sugar. It is an upper figure: "up to".

That there is no reading at all is ``NO_GRAVITY_WARNING``, said before the
plain move into conditioning and on the packaging sheet until its FG box is
filled in. A cider stopped with sorbate may be sweet, but only two equal
readings say that its yeast was not working any more:
``SORBATE_NEEDS_A_STILL_GRAVITY``.

Nothing here ever says that a bottle is safe. Where the limits and the advice
come from: ``docs/bottling-safely.md``.

Pure functions, no database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Container, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from modules.brewing_calculations import (
    co2_volumes_added_by_priming,
    co2_volumes_from_gravity_drop,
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
# The most any beer bottle is taken to be made for: the figure two bottling
# guides give for thick swing-top bottles. Only champagne bottles go further.
STRONG_BOTTLE_MAX_VOLUMES = 4.0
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


# Where a fermentation stands (``FermentationState.key``).
NO_READING = "no_reading"
WORKING = "working"
ABOVE_EXPECTED_FG = "above_expected"
STOPPED_HIGH = "stopped_high"
MEASURE_AGAIN = "measure_again"
END_NOT_KNOWN = "end_not_known"
FINISHED = "finished"
#: The ones that are a warning: a yeast that may go on in the bottle.
NOT_FINISHED = (WORKING, ABOVE_EXPECTED_FG, STOPPED_HIGH)

#: This far above the expected FG the beer is on its way, not stuck near the end.
FAR_ABOVE = 0.020

#: What to do about a beer that stopped too high, in the order to try it.
STOPPED_HIGH_ADVICE = (
    "Check the figure first: in plain water a hydrometer shows 1.000, and a "
    "refractometer reads too high once there is alcohol, unless it is corrected. Then "
    "warm the beer by a few degrees, within what the yeast likes, and stir the yeast up "
    "gently without splashing. Wait two or three days and measure again."
)


@dataclass(frozen=True)
class FermentationState:
    """Where the beer is, in a sentence, and what follows from it.

    ``co2_to_come``: the most CO2 its own sugar could still make, in volumes;
    None when that is not known or nothing worth counting. ``measure_again_at``:
    from when a next reading says something.
    """

    key: str
    says: str
    gravity: Optional[float] = None
    expected_fg: Optional[float] = None
    co2_to_come: Optional[float] = None
    measure_again_at: Optional[datetime] = None

    @property
    def warning(self) -> Optional[str]:
        return self.says if self.key in NOT_FINISHED else None

    @property
    def advice(self) -> Optional[str]:
        return STOPPED_HIGH_ADVICE if self.key == STOPPED_HIGH else None


def _every_fermenter_held_still(readings: Sequence[GravityReading]) -> bool:
    """Whether the gravity stands still in each fermenter that still reports.

    By its device or by hand; readings that name no fermenter are for all of them.
    """
    if not readings:
        return False
    newest = max(r.time for r in readings)
    by_instrument = _by_instrument(readings)
    batch_wide = by_instrument.pop((None, True), [])
    if _held_still(batch_wide):
        return True
    fermenters: Dict[Union[int, str, None], List[GravityReading]] = {}
    for (device, _), series in by_instrument.items():
        fermenters.setdefault(device, []).extend(series)
    current = [
        series
        for series in fermenters.values()
        if newest - max(r.time for r in series) <= READING_TOO_OLD
    ]
    return bool(current) and all(_held_still(series) for series in current)


def _co2_to_come(gravity: Optional[float], expected_fg: Optional[float]) -> Optional[float]:
    """What could still ferment, in volumes; None within a forecast's own miss."""
    if not is_above_expected(gravity, expected_fg):
        return None
    return co2_volumes_from_gravity_drop(gravity - expected_fg)


def fermentation_state(
    readings: Sequence[GravityReading],
    expected_fg: Optional[float],
    at: datetime,
    measured_fg: Optional[float] = None,
    *,
    stopped: bool = False,
    sweetening: Any = None,
    taken_off: Container[Union[int, str]] = (),
    confirmed: bool = False,
) -> FermentationState:
    """Where the beer is at ``at``, the moment it is packaged or looked at.

    ``readings`` are the batch's until then; ``measured_fg`` is the FG on the
    packaging record, read then. ``stopped``: a cider that was stabilised with
    sorbate. It may be sweet, but its gravity has to have held still.
    ``sweetening``: what a cider was sweetened with (``must.BackSweetening``);
    its own sugar is what counts. ``taken_off``: the devices that are off the
    batch while another is on it. Whether that one took their place or hangs in
    a second fermenter is not known, so a fall they saw still warns, and the
    warning says whose it is (#455). ``confirmed``: ``expected_fg`` is the
    brewer's own word for this beer, not a forecast.
    """
    readings = list(readings)
    if measured_fg is not None:
        readings.append(GravityReading(at, measured_fg))
    gravity = gravity_without_sweetener(readings, sweetening)
    if not readings and gravity is None:
        return FermentationState(
            NO_READING,
            "No gravity is recorded yet, so it is not known how far the beer is. "
            "Measure it when the foam has gone down and the airlock is quiet.",
            expected_fg=expected_fg,
        )
    by_instrument = _by_instrument(readings)
    last = _latest(by_instrument) if by_instrument else None
    next_reading = None if last is None else last.time + COMPARE_AFTER

    def state(key: str, says: str, *, to_come: Optional[float] = None) -> FermentationState:
        return FermentationState(
            key,
            says,
            gravity=gravity if last is None or sweetening is not None else last.gravity,
            expected_fg=expected_fg,
            co2_to_come=to_come,
            measure_again_at=(
                next_reading if key in (WORKING, ABOVE_EXPECTED_FG, STOPPED_HIGH, MEASURE_AGAIN)
                else None
            ),
        )

    to_come = _co2_to_come(gravity, expected_fg)
    falls = {
        instrument: fall
        for instrument, series in by_instrument.items()
        if (fall := _fall(series, at))
    }
    if falls:
        start, end = max(falls.values(), key=lambda fall: fall[0] - fall[1])
        if all(device in taken_off and not by_hand for device, by_hand in falls):
            return state(
                WORKING,
                f"The gravity was still falling, from {start:.3f} to {end:.3f}, by a "
                "hydrometer that is no longer on this batch. If another one took its "
                "place and has shown the same gravity for two or three days, that one "
                "counts. If not, bottles can burst and a keg builds up pressure.",
                to_come=to_come,
            )
        return state(
            WORKING,
            f"The gravity is still falling: from {start:.3f} to {end:.3f} in the last "
            "few days. If you package it now, bottles can burst and a keg builds up "
            "pressure. Wait until two readings, two or three days apart, are the same.",
            to_come=to_come,
        )

    if stopped:
        if gravity is None:
            # Known only since the sweetener raised it: it was no higher before.
            gravity = last.gravity
        still = any(map(_held_still, _around_sweetening(readings, sweetening)))
        if not still and is_above_expected(gravity, expected_fg):
            return state(ABOVE_EXPECTED_FG, SORBATE_NEEDS_A_STILL_GRAVITY)
    else:
        still = (
            _every_fermenter_held_still(readings)
            if sweetening is None
            else any(map(_held_still, _around_sweetening(readings, sweetening)))
        )
        if is_above_expected(gravity, expected_fg):
            return _above(state, gravity, expected_fg, to_come, last, at, still, sweetening)

    shown = gravity if last is None else last.gravity
    if not still:
        if expected_fg is None or sweetening is not None or stopped:
            return state(
                MEASURE_AGAIN,
                f"The gravity is {shown:.3f}. Only two equal readings, at least two days "
                "apart, show that the yeast has stopped.",
            )
        return state(
            MEASURE_AGAIN,
            f"The gravity is {shown:.3f}, and about {expected_fg:.3f} was expected: low "
            "enough to be finished. Only two equal readings, at least two days apart, "
            "show that the yeast has stopped.",
        )
    if sweetening is not None or stopped:
        return state(
            FINISHED,
            f"The last readings are the same: {shown:.3f}. You can bottle or keg it.",
        )
    if expected_fg is None:
        return state(
            END_NOT_KNOWN,
            f"The gravity stands still at {shown:.3f}, but no final gravity is known to "
            "compare it with, so HoppyBrew cannot say whether it stopped too early. "
            "Compare it with your recipe or your yeast: if it is clearly higher, do not "
            "bottle yet.",
        )
    if confirmed:
        return state(
            FINISHED,
            f"The last readings are the same: {shown:.3f}, and you said that "
            f"{expected_fg:.3f} is right for this beer. You can bottle or keg it.",
        )
    return state(
        FINISHED,
        f"The last readings are the same: {shown:.3f}, and about {expected_fg:.3f} was "
        "expected. You can bottle or keg it.",
    )


def _above(state, gravity, expected_fg, to_come, last, at, still, sweetening) -> FermentationState:
    """The states of a gravity that is clearly above the FG that was expected."""
    if sweetening is not None:
        return state(
            STOPPED_HIGH if still else ABOVE_EXPECTED_FG,
            f"The gravity was {gravity:.3f} before this was sweetened, and about "
            f"{expected_fg:.3f} was expected. The yeast can start again on what is left, "
            "even after two equal readings: bottles can burst and a keg builds up "
            "pressure.",
            to_come=to_come,
        )
    if still:
        return state(
            STOPPED_HIGH,
            f"The gravity has stopped at {last.gravity:.3f}, but about {expected_fg:.3f} was "
            "expected. Two equal readings are not enough here: the yeast can start again "
            f"in the bottle and make up to about {to_come:.1f} volumes of CO2 more. "
            "Bottles can burst and a keg builds up pressure.",
            to_come=to_come,
        )
    age = at - last.time
    if age > READING_TOO_OLD:
        return state(
            ABOVE_EXPECTED_FG,
            f"The last gravity reading is {age.days} days old. It was "
            f"{last.gravity:.3f}, and about {expected_fg:.3f} was expected. Measure "
            "again first: if fermentation has not finished, bottles can burst and a "
            "keg builds up pressure.",
            to_come=to_come,
        )
    if gravity - expected_fg > FAR_ABOVE:
        return state(
            ABOVE_EXPECTED_FG,
            f"The gravity is {last.gravity:.3f}, and about {expected_fg:.3f} is expected in "
            "the end: the beer is not finished. If you package it now, bottles can burst "
            "and a keg builds up pressure.",
            to_come=to_come,
        )
    return state(
        ABOVE_EXPECTED_FG,
        f"The gravity is {last.gravity:.3f}, and about {expected_fg:.3f} was expected: the "
        "beer is probably not finished. In the bottle the yeast could still make up to "
        f"about {to_come:.1f} volumes of CO2 more. Bottles can burst and a keg builds up "
        "pressure.",
        to_come=to_come,
    )


def fermentation_warning(*args: Any, **kwargs: Any) -> Optional[str]:
    """That the beer may not have finished fermenting, or None (``fermentation_state``)."""
    return fermentation_state(*args, **kwargs).warning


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
    if co2_volumes > STRONG_BOTTLE_MAX_VOLUMES:
        return (
            f"This comes to about {co2_volumes:.1f} volumes of CO2. Even strong beer "
            f"bottles are made for about {STRONG_BOTTLE_MAX_VOLUMES:.1f} at most, and above "
            "that they can burst. Check the figures and go lower."
        )
    return (
        f"This comes to about {co2_volumes:.1f} volumes of CO2. Ordinary beer "
        f"bottles are made for about {ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, "
        "and above that they can burst. Check what your bottles are made for."
    )


def _sugar_volumes(record: Any) -> Optional[float]:
    """What the sugar on the record adds; None when it does not say."""
    if record.carbonation_method != "priming":
        return None
    sugar = (record.packaged_volume_l, record.priming_sugar_g, record.priming_sugar_type)
    if None in sugar:
        return None
    try:
        return co2_volumes_added_by_priming(*sugar)
    except (ValueError, TypeError):
        return None


def most_co2_volumes(record: Any, start: Any, co2_to_come: float) -> Optional[float]:
    """The CO2 there can be in the end, if the beer's own sugar ferments too.

    What the record works out to, or without its figures what the beer holds
    already (``start``) and the sugar that is known, and ``co2_to_come``.
    """
    known = recorded_co2_volumes(record, start)
    if known is None:
        if start is None:
            return None
        known = start.volumes + (_sugar_volumes(record) or 0.0)
    return known + co2_to_come


def carbonation_warning(
    record: Any,
    start: Any = None,
    state: Optional[FermentationState] = None,
) -> Optional[str]:
    """Too much CO2 for the bottles, or primed well past the target.

    ``record`` is a batch or a packaging request. ``start`` is what the beer
    is estimated to hold already (``carbonation_estimate.StartingCo2``), for a
    record that lacks the temperature or the pressure: the sugar is known then,
    and the sentence says so when it leans on a temperature nobody filled in.
    ``state`` is where the fermentation stands: what can still ferment counts too.
    """
    unfinished = _unfinished_bottles_warning(record, start, state)
    if unfinished:
        return unfinished
    co2_volumes = recorded_co2_volumes(record, start)
    estimated = co2_volumes is None and start is not None
    if estimated and lacks_only_the_temperature(record):
        sugar = _sugar_volumes(record)
        co2_volumes = None if sugar is None else start.volumes + sugar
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


def _unfinished_bottles_warning(
    record: Any, start: Any, state: Optional[FermentationState]
) -> Optional[str]:
    """Bottles that burst if the beer ferments on in them, with the sugar counted."""
    if state is None or state.co2_to_come is None or not goes_into_bottles(record):
        return None
    most = most_co2_volumes(record, start, state.co2_to_come)
    if most is None or most <= ORDINARY_BOTTLE_MAX_VOLUMES:
        return None
    if _sugar_volumes(record):
        return (
            f"With the sugar the beer comes to about {most - state.co2_to_come:.1f} volumes "
            f"of CO2. If it ferments on to {state.expected_fg:.3f} in the bottles, that can "
            f"become about {most:.1f}. Ordinary beer bottles are made for about "
            f"{ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, strong ones for about "
            f"{STRONG_BOTTLE_MAX_VOLUMES:.1f}, and above that they can burst."
        )
    return (
        f"If the beer ferments on to {state.expected_fg:.3f} in the bottles, it can reach "
        f"about {most:.1f} volumes of CO2, without any sugar added. Ordinary beer bottles "
        f"are made for about {ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, strong ones for "
        f"about {STRONG_BOTTLE_MAX_VOLUMES:.1f}, and above that they can burst."
    )


def sugar_left_in_bottles_warning(
    gravity: float, expected_fg: float, most: Optional[float] = None
) -> str:
    """For bottles of a drink that stopped early, with a yeast nobody stopped.

    ``most``: the volumes of CO2 it can come to, with the sugar that was added.
    """
    if most is not None and most > ORDINARY_BOTTLE_MAX_VOLUMES:
        return (
            f"The gravity was {gravity:.3f} when this was bottled, and about "
            f"{expected_fg:.3f} was expected. If the yeast starts again, the bottles can "
            f"reach about {most:.1f} volumes of CO2. Ordinary beer bottles are made for about "
            f"{ORDINARY_BOTTLE_MAX_VOLUMES:.1f} at most, and above that they can burst. Keep "
            "them cold, in a closed box: the cold holds the yeast back."
        )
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
