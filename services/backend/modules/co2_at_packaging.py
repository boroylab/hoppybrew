"""The CO2 a batch's beer holds when it is packaged, read from the database.

What the conditioning page starts its curve from, and what the packaging
sheet's warning counts with while the beer's temperature is not filled in: one
answer, so the page cannot warn of something the sheet kept quiet about.

The model is ``modules/carbonation_estimate``; this only loads what it needs.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from modules import carbonation_estimate as model
from modules import fermentation_plan
from modules.batch_plan import plan_of
from modules.readings_that_count import beer_temperature, counted_until

# Readings this long before packaging are enough for the warm end of
# fermentation and the cold crash before it, unless the beer was cold all along.
_BEFORE_PACKAGING = timedelta(
    days=model.COLD_CRASH_LOOKBACK_DAYS + model.WARM_END_WINDOW_DAYS + 1
)


def load_readings(db: Session, batch_id: int, *criteria) -> List[model.Reading]:
    """The batch's temperatures and pressures that count: not hidden, not dated in
    the future (#313), and without a temperature that cannot be right (#312) or was
    not the beer's (#436)."""
    rows = (
        db.query(
            models.FermentationReadings.timestamp,
            models.FermentationReadings.temperature,
            models.FermentationReadings.pressure_bar,
            models.FermentationReadings.raw,
        )
        .filter(
            models.FermentationReadings.batch_id == batch_id,
            models.FermentationReadings.excluded.is_(False),
            models.FermentationReadings.timestamp <= counted_until(),
            *criteria,
        )
        .order_by(models.FermentationReadings.timestamp)
        .all()
    )
    return [
        replace(model.reading_from_row(row), temperature_c=beer_temperature(row)) for row in rows
    ]


def estimated_start(
    db: Session,
    batch,
    method: str,
    packaged_at: datetime,
    priming_temp_c: Optional[float],
    priming_pressure_psi: Optional[float] = None,
) -> model.StartingCo2:
    """What fermentation left in the beer, with the priming record's own figures.

    Bottles are counted the way the priming sum counts them. The temperature
    and the pressure on the record each come before the readings and the plan.
    """
    before = load_readings(
        db,
        batch.id,
        models.FermentationReadings.timestamp < packaged_at,
        models.FermentationReadings.timestamp >= packaged_at - _BEFORE_PACKAGING,
    )
    if model.stood_cold(before, packaged_at):
        # Lagered: it was last warm before those days.
        before = load_readings(
            db, batch.id, models.FermentationReadings.timestamp < packaged_at
        )
    profile = plan_of(batch)
    steps = fermentation_plan.lay_out(
        list(profile.steps) if profile is not None else [],
        batch.fermentation_started_at,
    )
    estimate = model.starting_co2(before, packaged_at, steps)
    if method != "bottles":
        return estimate
    if priming_temp_c is not None:
        estimate = replace(
            estimate, temperature_c=float(priming_temp_c), temperature_source="bottling"
        )
    if priming_pressure_psi is not None:
        estimate = replace(
            estimate,
            pressure_psi=float(priming_pressure_psi),
            pressure_source="bottling" if priming_pressure_psi > 0 else "none",
        )
    return replace(
        estimate,
        volumes=model.residual_volumes(estimate.temperature_c, estimate.pressure_psi),
    )
