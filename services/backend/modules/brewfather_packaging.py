"""What a Brewfather batch measured and how it was packaged, as batch columns (#656).

Brewfather keeps a batch's packaging on the batch itself: ``bottlingDate``
(epoch milliseconds), ``carbonationType`` and a few ``measured*`` keys. The
importer stores them in ``brewfather_data`` (``bottlingDate``,
``carbonation.type``, ``measured.*``) and, since #656, also writes them into
the packaging columns ``0064`` added. A one-off backfill (#656) filled the
same columns for batches imported before that.

The rules are the ones the one-time ``0065`` backfill used on the batches
imported in April 2026, so a batch imported today gets the same record those
did:

- ``packaging_date`` is ``bottlingDate`` read as a calendar day in
  ``Europe/Oslo``. Date-only entries in Brewfather are local midnight, which
  is 22:00 or 23:00 the day before in UTC; ``0065``'s docstring has the
  measurement.
- ``carbonation_method``: ``Keg (Force)`` -> ``forced``, ``Sugar`` ->
  ``priming``. Any other value is left unset.
- ``package_type``: ``keg`` for ``Keg (Force)`` only. ``Sugar`` does not say
  whether it went into bottles or a primed keg.
- ``measured_og`` (only above 1.0: 1.0 is Brewfather's placeholder),
  ``measured_fg``, ``measured_abv``, ``packaged_volume_l``
  (``measuredBottlingSize``).
- ``measuredBottlingTemp`` goes to ``priming_temp_c`` for a primed batch and
  to ``carb_temp_c`` for a force-carbonated one.

Not written, because Brewfather has no value for them or the value is not
the brewer's: ``carb_pressure_psi`` (``carbonationForce`` is Brewfather's
derived default), ``target_co2_volumes``, ``priming_sugar_type``,
``priming_sugar_g`` and ``ready_to_drink_date``.

**The packaging only for a batch that was packaged.** A Brewfather batch still
being planned, brewed or fermented carries the recipe's default carbonation
type and, possibly, a bottling date that is a plan. Presented as a packaging
record those would be facts nobody recorded, so they wait.

**What was measured, at any stage (#275).** The gravities above, and of the brew
day:

- ``pre_boil_gravity`` (``measuredPreBoilGravity``), ``pre_boil_volume_l``
  (``measuredBoilSize``) and ``fermenter_volume_l`` (``measuredBatchSize``).
- An ABV of a batch not packaged yet only beside a final gravity: before that
  Brewfather has nothing to work it out from.
- A volume equal to the recipe's own is left out: Brewfather can fill the box in
  with the plan (``0082``), and a plan in these columns would read as no loss.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from Database.enums import BatchStatus

#: The zone Brewfather's dates were entered in (``0065``), when the browser that
#: imports them does not say (#410).
BREWER_TIMEZONE = ZoneInfo("Europe/Oslo")

#: Brewfather's ``carbonationType`` -> ``batches.carbonation_method``.
CARBONATION_TYPE_MAP = {
    "Keg (Force)": "forced",
    "Sugar": "priming",
}

#: Brewfather's ``carbonationType`` -> ``batches.package_type``.
PACKAGE_TYPE_MAP = {
    "Keg (Force)": "keg",
}

#: An OG at or below this is a placeholder (1.000 is water), not a reading.
MIN_CREDIBLE_OG = 1.0

#: Statuses in which a batch has been packaged. Brewfather's "Conditioning"
#: comes after bottling, so it counts.
PACKAGED_STATUSES = frozenset(
    {
        BatchStatus.CONDITIONING.value,
        BatchStatus.PACKAGING.value,
        BatchStatus.COMPLETE.value,
        BatchStatus.ARCHIVED.value,
    }
)

#: What the batch page takes for a gravity and for a volume in litres
#: (``Database/Schemas/batches.py``).
GRAVITY_RANGE = (0.98, 1.25)
MAX_VOLUME_L = 2000.0

#: Every column ``packaging_values`` can return.
COLUMNS = (
    "pre_boil_gravity",
    "pre_boil_volume_l",
    "fermenter_volume_l",
    "packaging_date",
    "package_type",
    "packaged_volume_l",
    "measured_og",
    "measured_fg",
    "measured_abv",
    "carbonation_method",
    "priming_temp_c",
    "carb_temp_c",
)


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, bytes)):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def as_float(value: Any) -> Optional[float]:
    """A number of the export. "18,5" is 18.5: a program writes no thousands.

    NaN and infinity, which Python reads from JSON, are none: with one of them in
    a recipe, the list of all recipes could not be shown.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and value.count(",") == 1 and "." not in value:
        value = value.replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _gravity(value: Any) -> Optional[float]:
    gravity = as_float(value)
    low, high = GRAVITY_RANGE
    return gravity if gravity is not None and low <= gravity <= high else None


def _volume(value: Any) -> Optional[float]:
    volume = as_float(value)
    return volume if volume is not None and 0 < volume <= MAX_VOLUME_L else None


def bottling_day(value: Any, zone: Optional[ZoneInfo] = None) -> Optional[date]:
    """Epoch milliseconds -> the calendar day where the brewer is.

    ``0``, ``None`` and ``""`` all mean unset in Brewfather's export.
    """
    if not value or isinstance(value, bool):
        return None
    try:
        milliseconds = int(value)
    except (TypeError, ValueError):
        return None
    try:
        return datetime.fromtimestamp(milliseconds / 1000.0, tz=zone or BREWER_TIMEZONE).date()
    except (OverflowError, OSError, ValueError):
        return None


def _measured_values(
    measured: Dict[str, Any], planned: Dict[str, Any], packaged: bool
) -> Dict[str, Any]:
    values: Dict[str, Any] = {}

    original_gravity = _gravity(measured.get("measuredOg"))
    if original_gravity is not None and original_gravity > MIN_CREDIBLE_OG:
        values["measured_og"] = original_gravity

    final_gravity = _gravity(measured.get("measuredFg"))
    if final_gravity is not None:
        values["measured_fg"] = final_gravity

    abv = as_float(measured.get("measuredAbv"))
    if abv is not None and (packaged or final_gravity is not None):
        values["measured_abv"] = abv

    before_boil = _gravity(measured.get("measuredPreBoilGravity"))
    if before_boil is not None and before_boil > MIN_CREDIBLE_OG:
        values["pre_boil_gravity"] = before_boil

    for column, key, plan in (
        ("pre_boil_volume_l", "measuredBoilSize", "boilSize"),
        ("fermenter_volume_l", "measuredBatchSize", "batchSize"),
    ):
        volume = _volume(measured.get(key))
        if volume is not None and volume != as_float(planned.get(plan)):
            values[column] = volume

    return values


def packaging_values(
    brewfather_data: Any,
    status: Optional[str],
    recipe: Optional[Dict[str, Any]] = None,
    zone: Optional[ZoneInfo] = None,
) -> Dict[str, Any]:
    """The measured and packaging columns for one batch, by column name.

    ``brewfather_data`` is the batch's stored blob (or the one the importer is
    about to store); ``status`` is the batch's HoppyBrew status; ``recipe`` is
    the file's recipe, whose planned volumes are not measurements. A column
    with no source value is left out, never returned as ``None``. The packaging
    itself is there only for one of ``PACKAGED_STATUSES``.
    """
    data = _as_dict(brewfather_data)
    measured = data.get("measured") if isinstance(data.get("measured"), dict) else {}
    values = _measured_values(measured, recipe or {}, status in PACKAGED_STATUSES)
    if status not in PACKAGED_STATUSES:
        return values

    carbonation = (
        data.get("carbonation") if isinstance(data.get("carbonation"), dict) else {}
    )
    carbonation_type = carbonation.get("type")

    packaged = bottling_day(data.get("bottlingDate"), zone)
    if packaged is not None:
        values["packaging_date"] = packaged

    method = CARBONATION_TYPE_MAP.get(carbonation_type)
    if method is not None:
        values["carbonation_method"] = method

    package_type = PACKAGE_TYPE_MAP.get(carbonation_type)
    if package_type is not None:
        values["package_type"] = package_type

    volume = _volume(measured.get("measuredBottlingSize"))
    if volume is not None:
        values["packaged_volume_l"] = volume

    temperature = as_float(measured.get("measuredBottlingTemp"))
    if temperature is not None:
        if method == "priming":
            values["priming_temp_c"] = temperature
        elif method == "forced":
            values["carb_temp_c"] = temperature

    return values
