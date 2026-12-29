"""How carbonated a kegged or bottled batch is by now, as an estimate.

``GET /batches/{batch_id}/conditioning/carbonation`` answers what the
conditioning page shows: the target, the CO2 the beer started with, where it
is now, where it is heading and when it is ready, with the curve to draw.
``modules/carbonation_estimate`` has the model and its constants.

Read-only and computed on every request: a reading added, a pressure
corrected or a new target shows on the next load with nothing to keep in
sync. The endpoint loads; the module computes.
"""

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import SOURCE_MANUAL, utcnow
from Database.Schemas.carbonation_estimate import CarbonationEstimate
from api.endpoints.batch_dates import brewer_zone
from database import get_db
from modules import carbonation_estimate as model
from modules import batch_service, must, packaging_checks
from modules.brewing_calculations import PSI_TO_BAR, co2_volumes_added_by_priming
from modules.co2_at_packaging import estimated_start, load_readings

router = APIRouter()

# The statuses in which the beer is conditioning now (``packaging`` is the
# legacy one, read as conditioning).
_CONDITIONING = ("conditioning", "packaging")
_FINISHED = ("complete", "archived")
# There may be bottles of it left.
_IN_STORAGE = _CONDITIONING + ("complete",)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _bar(psi: Optional[float]) -> Optional[float]:
    return None if psi is None else round(psi * PSI_TO_BAR, 3)


def _method(batch) -> Optional[str]:
    """``keg``, ``bottles``, or None for a beer packaged still."""
    if batch.carbonation_method == "none":
        return None
    if batch.package_type == "bottles" or batch.carbonation_method == "priming":
        return "bottles"
    return "keg"


def _history_times(db: Session, batch_id: int, to_statuses) -> List[datetime]:
    rows = (
        db.query(models.BatchWorkflowHistory.changed_at)
        .filter(
            models.BatchWorkflowHistory.batch_id == batch_id,
            models.BatchWorkflowHistory.to_status.in_(to_statuses),
        )
        .order_by(models.BatchWorkflowHistory.changed_at.desc())
        .all()
    )
    return [_aware(changed_at) for (changed_at,) in rows if changed_at is not None]


def _midnight(day: date, zone: Optional[tzinfo]) -> datetime:
    return datetime.combine(day, time.min, tzinfo=zone or timezone.utc).astimezone(timezone.utc)


def packaged_at(db: Session, batch, zone: Optional[tzinfo] = None) -> datetime:
    """The moment the beer went into the keg or the bottles.

    The packaging record holds a date. The batch's move into conditioning
    holds a time, and when it happened within a day of that date it is the
    packaging run itself (``record_packaging`` writes both together), so that
    time is used. Otherwise the packaging date on the brewer's calendar (``zone``,
    else UTC): from its start, or from the last reading of that day that was
    taken in the fermenter. An evening in America is the next day in UTC (#443).
    """
    day = batch.packaging_date
    moves = _history_times(db, batch.id, ("conditioning",))
    for moved in moves:
        if abs((moved.date() - day).days) <= 1:
            return moved
    start, end = _midnight(day, zone), _midnight(day + timedelta(days=1), zone)
    last = _last_in_the_fermenter(db, batch.id, start, end, moves[0] if moves else None)
    return start if last is None else last + timedelta(seconds=1)


def _last_in_the_fermenter(
    db: Session, batch_id: int, start: datetime, end: datetime, recorded_at: Optional[datetime]
) -> Optional[datetime]:
    """The last reading of the packaging day that is not the keg's or the bottles'.

    One with a gravity, which is measured before the beer is packaged, or one
    entered before the packaging was (#364).
    """
    in_the_fermenter = models.FermentationReadings.gravity.isnot(None)
    if recorded_at is not None:
        in_the_fermenter |= models.FermentationReadings.created_at < recorded_at
    last = (
        db.query(func.max(models.FermentationReadings.timestamp))
        .filter(
            models.FermentationReadings.batch_id == batch_id,
            models.FermentationReadings.source == SOURCE_MANUAL,
            models.FermentationReadings.timestamp >= start,
            models.FermentationReadings.timestamp < end,
            in_the_fermenter,
        )
        .scalar()
    )
    return None if last is None else _aware(last)


def _left_conditioning_at(db: Session, batch) -> Optional[datetime]:
    """When a finished batch left conditioning, if the history says."""
    for status in _FINISHED:
        times = _history_times(db, batch.id, (status,))
        if times:
            return times[0]
    return None


def _carbonates_warm(batch, sugar_left: bool = False) -> bool:
    """Whether priming sugar is what carbonates it, so that it belongs at 18-22 C.

    The one answer for the header, the chart and the advice in Setup. Not for
    beer that got its CO2 before the bottling, a cider whose yeast is stopped,
    and above all not one that can ferment again, on a sweetener or on sugar of
    its own that was left (``sugar_left``): warm, its bottles burst (#305, #337).
    """
    if sugar_left:
        return False
    if batch.carbonation_method == "forced" or batch.priming_sugar_g == 0:
        return False
    if batch.carbonation_method != "priming" and batch.priming_sugar_g is None:
        return False
    return not must.yeast_is_stopped(batch) and not must.refermentation_risk(batch)


def _target(
    batch, method: Optional[str], requested: Optional[float], sugar_left: bool = False
) -> dict:
    if batch.target_co2_volumes is not None and batch.target_co2_volumes > 0:
        volumes, source = float(batch.target_co2_volumes), "batch"
    elif requested is not None:
        volumes, source = float(requested), "request"
    else:
        volumes, source = model.DEFAULT_TARGET_VOLUMES, "default"
    target = {"volumes": volumes, "source": source}
    if method == "bottles":
        if _carbonates_warm(batch, sugar_left):
            target["temperature_range_c"] = list(model.BOTTLE_TARGET_TEMP_RANGE_C)
    else:
        temperature = _keg_temperature(batch)
        psi = model.pressure_for_volumes(temperature, volumes)
        target.update(
            temperature_c=temperature,
            pressure_psi=round(psi, 2),
            pressure_bar=_bar(psi),
        )
    return target


def _keg_temperature(batch) -> float:
    """The keg temperature: the conditioning one, the record's, or 3 C."""
    for value in (batch.conditioning_temp_c, batch.carb_temp_c):
        if value is not None:
            return float(value)
    return model.DEFAULT_KEG_TEMP_C


def _start(db: Session, batch, method: str, started_at: datetime) -> dict:
    """The CO2 in the beer at packaging: the estimate, and the override."""
    estimate = estimated_start(
        db, batch, method, started_at, batch.priming_temp_c, batch.priming_pressure_psi
    )
    override = batch.packaged_co2_volumes
    return {
        "volumes": round(estimate.volumes if override is None else override, 3),
        "source": "estimate" if override is None else "override",
        "estimated_volumes": round(estimate.volumes, 3),
        "temperature_c": round(estimate.temperature_c, 2),
        "pressure_psi": round(estimate.pressure_psi, 2),
        "pressure_bar": _bar(estimate.pressure_psi),
        "temperature_source": estimate.temperature_source,
        "pressure_source": estimate.pressure_source,
    }


# What the priming sum cannot do without. The beer's temperature is not here:
# without it the start is worked out from the fermentation, and says so.
_PRIMING_FIELDS = ("priming_sugar_g", "packaged_volume_l", "priming_sugar_type")


def _primed(batch, sugar_left: bool = False) -> dict:
    """What the recorded sugar adds, or why that cannot be said.

    ``{"added": volumes}``, or the ``reason`` (and what is ``missing``) for an
    answer without a curve: a curve without the sugar would be a guess drawn
    as if it were known.
    """
    if batch.carbonation_method == "forced":
        return {"reason": "carbonated_before_bottling"}
    if must.yeast_is_stopped(batch):
        return {"reason": "stabilised"}
    if sugar_left or must.refermentation_risk(batch):
        # How much of that sugar ferments too is not known: a curve of the
        # priming sugar alone would show bottles that may burst as on target.
        return {"reason": "can_ferment_again"}
    missing = [field for field in _PRIMING_FIELDS if getattr(batch, field) is None]
    if not missing:
        try:
            return {
                "added": co2_volumes_added_by_priming(
                    batch.packaged_volume_l,
                    batch.priming_sugar_g,
                    batch.priming_sugar_type,
                )
            }
        except ValueError:
            # A volume of 0 from before the record was checked.
            missing = ["packaged_volume_l"]
    return {"reason": "no_priming_sugar", "missing": missing}


def _keg_time_constant(keg) -> float:
    return round(model.keg_time_constant(keg.volume_l, keg.size_l), 3)


def _points(summary: dict) -> List[dict]:
    return [
        {"time": point["time"], "volumes": round(point["volumes"], 3)}
        for point in summary["curve"]
    ]


def _per_keg(kegs, time_constants, slowest, keg_curve, target_volumes, as_of) -> dict:
    """``kegs`` and ``curves`` of the answer: one curve per fill level.

    ``slowest`` is the summary already made for ``time_constants[0]``. The
    other curves are drawn as far as that one, so the chart's lines end
    together.
    """
    if not kegs:
        return {"kegs": [], "curves": []}
    summaries = {time_constants[0]: slowest}
    end = slowest["curve"][-1]["time"]
    for tau_days in time_constants[1:]:
        summaries[tau_days] = model.summarise(
            "keg", keg_curve(tau_days), target_volumes, as_of, draw_until=end
        )
    curves = [
        {
            "time_constant_days": tau_days,
            "kegs": [k.position for k in kegs if _keg_time_constant(k) == tau_days],
            "points": _points(summaries[tau_days]),
        }
        for tau_days in time_constants
    ]
    answer = []
    for keg in kegs:
        tau_days = _keg_time_constant(keg)
        summary = summaries[tau_days]
        answer.append(
            {
                "position": keg.position,
                "label": keg.label,
                "size_l": keg.size_l,
                "volume_l": keg.volume_l,
                "time_constant_days": tau_days,
                "current_volumes": round(summary["current_volumes"], 3),
                "percent": round(summary["percent"], 1),
                "outcome": summary["outcome"],
                "ready_at": summary["ready_at"],
                "curve": time_constants.index(tau_days),
            }
        )
    return {"kegs": answer, "curves": curves}


def build_estimate(
    db: Session,
    batch,
    now: datetime,
    requested_target: Optional[float] = None,
    zone: Optional[tzinfo] = None,
) -> dict:
    """The whole answer for a batch, as the response model takes it.

    ``zone`` is the brewer's, for the day it was packaged.
    """
    method = _method(batch)
    sugar_left = None
    if batch.packaging_date is not None and packaging_checks.goes_into_bottles(batch):
        sugar_left = batch_service.sugar_left_warning(db, batch)
    answer = {
        "batch_id": batch.id,
        "available": False,
        "warning": sugar_left if batch.status in _IN_STORAGE else None,
    }
    if method is None:
        return {**answer, "reason": "not_carbonated"}
    target = _target(batch, method, requested_target, sugar_left is not None)
    answer.update(target=target)
    if batch.packaging_date is None:
        # Nothing says when, or into what: the target is all there is.
        return {**answer, "reason": "no_packaging_record"}
    primed = _primed(batch, sugar_left is not None) if method == "bottles" else {}
    if "reason" in primed:
        return {**answer, **primed}

    started_at = packaged_at(db, batch, zone)
    start = _start(db, batch, method, started_at)
    since = load_readings(
        db,
        batch.id,
        models.FermentationReadings.source == SOURCE_MANUAL,
        models.FermentationReadings.timestamp >= started_at,
    )
    # One time constant per fill level, slowest first; a batch that does not
    # list its kegs has the full keg's.
    kegs = list(batch.kegs) if method == "keg" else []
    time_constants = sorted(
        {_keg_time_constant(keg) for keg in kegs}, reverse=True
    ) or [model.KEG_TIME_CONSTANT_DAYS]

    def keg_curve(tau_days: float):
        recorded = batch.carb_pressure_psi
        return model.keg_pieces(
            started_at,
            start["volumes"],
            since,
            temperature_c=target["temperature_c"],
            pressure_psi=(
                target["pressure_psi"] if recorded is None else float(recorded)
            ),
            first_source="target" if recorded is None else "record",
            tau_days=tau_days,
        )

    if method == "keg":
        pieces = keg_curve(time_constants[0])
    else:
        # Not ``priming_temp_c``: that is how warm the beer was in the fermenter.
        known = batch.conditioning_temp_c
        pieces = model.bottle_pieces(
            started_at,
            start["volumes"],
            primed["added"],
            since,
            temperature_c=model.DEFAULT_BOTTLE_TEMP_C if known is None else float(known),
            first_source="default" if known is None else "record",
        )

    # A finished batch's curve stops where it left conditioning.
    if batch.status in _CONDITIONING:
        as_of = now
    else:
        as_of = _left_conditioning_at(db, batch)
    summary = model.summarise(method, pieces, target["volumes"], as_of)
    per_keg = _per_keg(
        kegs, time_constants, summary, keg_curve, target["volumes"], as_of
    )
    conditions = summary.pop("conditions")
    # Of kegs and bottles, the bottles can still burst (#337).
    warning = answer["warning"]
    if method == "bottles" and batch.status in _IN_STORAGE:
        warning = packaging_checks.bottles_in_storage_warning(
            batch, summary["settles_at_volumes"]
        )
    return {
        **answer,
        **per_keg,
        "available": True,
        "warning": warning,
        "method": method,
        "started_at": started_at,
        "start": start,
        **summary,
        "current_volumes": round(summary["current_volumes"], 3),
        "percent": round(summary["percent"], 1),
        "settles_at_volumes": round(summary["settles_at_volumes"], 3),
        "conditions": {
            "temperature_c": round(conditions["temperature_c"], 2),
            "pressure_psi": (
                None
                if conditions["pressure_psi"] is None
                else round(conditions["pressure_psi"], 2)
            ),
            "pressure_bar": _bar(conditions["pressure_psi"]),
            "source": conditions["source"],
        },
        "curve": _points(summary),
    }


@router.get(
    "/batches/{batch_id}/conditioning/carbonation",
    response_model=CarbonationEstimate,
    tags=["fermentation"],
    summary="An estimate of how carbonated the kegged or bottled beer is",
)
def get_carbonation_estimate(
    batch_id: int,
    target_co2_volumes: Optional[float] = Query(
        None,
        gt=0,
        le=6,
        description=(
            "The target to estimate towards when the batch has none saved "
            "(the page's suggestion for the beer's style)"
        ),
    ),
    tz: Optional[str] = Query(
        None,
        max_length=64,
        description="The brewer's time zone, for the day it was packaged; defaults to UTC",
    ),
    db: Session = Depends(get_db),
):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return CarbonationEstimate(
        **build_estimate(db, batch, utcnow(), target_co2_volumes, brewer_zone(tz))
    )
