"""Where a batch's fermentation stands, and the brewer's word on its FG.

``GET /batches/{batch_id}/fermentation-state`` is the sentence on the
fermentation page. It comes from the function that gives the packaging sheet
its warnings (``modules/packaging_checks.fermentation_state``), so the two
cannot disagree.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from database import get_db
from modules import batch_service, final_gravity

router = APIRouter()


def _batch(db: Session, batch_id: int):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.get(
    "/batches/{batch_id}/fermentation-state",
    response_model=schemas.FermentationState,
    summary="Where the beer is, and what to do next",
)
def get_fermentation_state(batch_id: int, db: Session = Depends(get_db)):
    """Still working, stopped too high, one more reading, or finished."""
    return batch_service.fermentation_state_now(db, _batch(db, batch_id))


@router.put(
    "/batches/{batch_id}/right-final-gravity",
    response_model=schemas.FermentationState,
    summary="Say that this final gravity is right for this beer",
)
def say_final_gravity_is_right(
    batch_id: int, payload: schemas.RightFinalGravity, db: Session = Depends(get_db)
):
    """For a beer that is meant to stop higher than the forecast.

    Kept with the batch as a note on its timeline. A gravity that still falls
    warns all the same. Refused (422) for a drink without wort: all of a cider's
    sugar ferments, so there the Stabilise step says it.
    """
    batch = _batch(db, batch_id)
    if not final_gravity.can_be_said(batch):
        raise HTTPException(
            status_code=422,
            detail="All the sugar in this drink can ferment, so a high gravity is only "
            "right once the yeast is stopped. Record the Stabilise step instead.",
        )
    final_gravity.say(db, batch, payload.gravity)
    db.commit()
    db.refresh(batch)
    return batch_service.fermentation_state_now(db, batch)


@router.delete(
    "/batches/{batch_id}/right-final-gravity",
    status_code=204,
    summary="Take that back: the expected final gravity counts again",
)
def take_final_gravity_back(batch_id: int, db: Session = Depends(get_db)):
    final_gravity.take_back(db, _batch(db, batch_id))
    db.commit()
    return Response(status_code=204)
