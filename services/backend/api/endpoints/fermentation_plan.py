"""The batch's fermentation profile laid out from its pitch time.

``GET /batches/{batch_id}/fermentation/plan`` answers "what should the beer be
doing now, and next": the profile's steps with dates, the current step, and a
target temperature/pressure series for the fermentation chart to draw behind
the readings. See
``modules/fermentation_plan`` for the rules (ramp then hold, stepped pressure).

Computed on every request: a corrected pitch time shows on the next load with
nothing to keep in sync. A profile edited after the batch has started does not
(#359): the batch keeps its plan until ``POST .../fermentation/plan/take-over``.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import utcnow
from Database.Schemas.fermentation_plan import FermentationPlan
from database import get_db
from modules import batch_annotations, batch_plan, fermentation_plan

router = APIRouter()


@router.get(
    "/batches/{batch_id}/fermentation/plan",
    response_model=FermentationPlan,
    tags=["fermentation"],
    summary="The batch's fermentation profile laid out in time",
)
def get_fermentation_plan(batch_id: int, db: Session = Depends(get_db)):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    profile = batch_plan.plan_of(batch)
    steps = list(profile.steps) if profile is not None else []
    plan = fermentation_plan.build_plan(
        steps,
        batch.fermentation_started_at,
        utcnow(),
        profile=(
            {
                "id": profile.id,
                "name": profile.name,
                "is_pressurized": profile.is_pressurized,
            }
            if profile is not None
            else None
        ),
    )
    return FermentationPlan(
        batch_id=batch.id, profile_changed=batch_plan.profile_changed(batch), **plan
    )


@router.post(
    "/batches/{batch_id}/fermentation/plan/take-over",
    response_model=FermentationPlan,
    tags=["fermentation"],
    summary="Use the changed fermentation profile for a batch that has started",
)
def take_over_changed_profile(batch_id: int, db: Session = Depends(get_db)):
    """The batch follows its profile as it is now; its plan notes move along."""
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if batch.fermentation_profile is None:
        raise HTTPException(status_code=409, detail="The fermentation profile of this batch is gone.")
    batch.fermentation_plan = None
    batch_annotations.sync_plan_notes(db, batch)
    db.commit()
    return get_fermentation_plan(batch_id, db)
