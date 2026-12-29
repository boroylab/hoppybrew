"""CRUD endpoints for per-batch task scheduling."""

from typing import ClassVar, Dict, FrozenSet, List, Optional
from datetime import date, datetime, time, timezone
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from api.endpoints.batch_dates import brewer_zone, tasks_by_batch
from database import get_db
from Database.Models.batch_tasks import BatchTask
from Database.Models.batches import Batches
from Database.Schemas.strict_input import WriteModel
from Database.enums import BatchStatus
from Database.timestamps import utc_now
from modules.batch_dates import BREW, NOT_PACKAGED, PACKAGE, READY, leading_task
from modules.dashboard_summary import aware, brew_day

router = APIRouter()


# ── Schemas ────────────────────────────────────────────────────────────────────

class TaskCreate(WriteModel):
    title: str
    is_milestone: bool = False
    milestone_type: Optional[str] = None
    scheduled_date: Optional[date] = None
    duration_days: Optional[float] = None
    notes: Optional[str] = None
    sort_order: int = 0
    parent_id: Optional[int] = None


class TaskUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"title", "is_milestone", "sort_order"})

    title: Optional[str] = None
    is_milestone: Optional[bool] = None
    milestone_type: Optional[str] = None
    scheduled_date: Optional[date] = None
    duration_days: Optional[float] = None
    completed_at: Optional[datetime] = None
    notes: Optional[str] = None
    sort_order: Optional[int] = None
    parent_id: Optional[int] = None


class TaskOut(BaseModel):
    id: int
    batch_id: int
    parent_id: Optional[int]
    title: str
    is_milestone: bool
    milestone_type: Optional[str]
    scheduled_date: Optional[date]
    duration_days: Optional[float]
    completed_at: Optional[datetime]
    notes: Optional[str]
    sort_order: int

    model_config = ConfigDict(from_attributes=True)


class ReorderRequest(WriteModel):
    ordered_ids: List[int]


# ── Endpoints ─────────────────────────────────────────────────────────────────

def _get_batch_or_404(batch_id: int, db: Session) -> Batches:
    batch = db.query(Batches).filter(Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.get("/batch-tasks", response_model=Dict[int, List[TaskOut]])
def list_all_tasks(db: Session = Depends(get_db)):
    """Return every batch's tasks in ONE query, grouped by batch_id.

    Replaces the calendar page's per-batch fan-out — it used to fire one
    ``GET /batches/{id}/tasks`` per batch concurrently, which floods the DB
    connection pool and can deadlock the backend. One request, one query.
    """
    rows = (
        db.query(BatchTask)
        .order_by(BatchTask.batch_id, BatchTask.sort_order, BatchTask.id)
        .all()
    )
    grouped: Dict[int, List[BatchTask]] = {}
    for task in rows:
        grouped.setdefault(task.batch_id, []).append(task)
    return grouped


@router.get("/batches/{batch_id}/tasks", response_model=List[TaskOut])
def list_tasks(batch_id: int, db: Session = Depends(get_db)):
    _get_batch_or_404(batch_id, db)
    return (
        db.query(BatchTask)
        .filter(BatchTask.batch_id == batch_id)
        .order_by(BatchTask.sort_order, BatchTask.id)
        .all()
    )


@router.post("/batches/{batch_id}/tasks", response_model=TaskOut, status_code=201)
def create_task(batch_id: int, body: TaskCreate, db: Session = Depends(get_db)):
    _get_batch_or_404(batch_id, db)
    task = BatchTask(batch_id=batch_id, **body.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _move_own_date(db: Session, task: BatchTask, tz: Optional[str]) -> None:
    """Write the new day of a task to the batch, where the batch has that date.

    The calendar and the dashboard go by the batch's own date
    (``modules/batch_dates``). Without one they go by the task, as they did.
    """
    db.flush()
    batch, day = _get_batch_or_404(task.batch_id, db), task.scheduled_date
    siblings = tasks_by_batch(db, [batch.id])[batch.id]
    kind = next(
        (k for k in (BREW, PACKAGE, READY)
         if (lead := leading_task(siblings, k)) is not None and lead.id == task.id),
        None,
    )
    # A packaging taken back is only a record: its days do not count (#411).
    packaged = (batch.status or "").lower() not in NOT_PACKAGED
    if kind == BREW and batch.brew_date is not None and day is not None:
        zone = brewer_zone(tz) or timezone.utc
        if brew_day(batch.brew_date, zone) == day:
            return
        if (batch.status or "").lower() != BatchStatus.PLANNING.value:
            raise HTTPException(
                status_code=409,
                detail="This batch is brewed already, and its day is the brew date. "
                "Change it under Edit Batch Details.",
            )
        moment = aware(batch.brew_date)
        if moment.astimezone(timezone.utc).time() == time.min:  # a day without a time
            batch.brew_date = datetime.combine(day, time.min, timezone.utc)
        else:
            local = moment.astimezone(zone)
            batch.brew_date = datetime.combine(day, local.time(), zone).astimezone(timezone.utc)
    elif kind == PACKAGE and batch.packaging_date is not None and packaged:
        if batch.packaging_date != day:
            raise HTTPException(
                status_code=409,
                detail="This batch is packaged already, and its day is the one in the "
                "packaging record. Change it there.",
            )
    elif kind == PACKAGE and batch.planned_packaging_date is not None:
        batch.planned_packaging_date = day
    elif kind == READY and batch.ready_to_drink_date is not None and packaged:
        batch.ready_to_drink_date = day


@router.patch("/batches/{batch_id}/tasks/{task_id}", response_model=TaskOut)
def update_task(
    batch_id: int,
    task_id: int,
    body: TaskUpdate,
    tz: Optional[str] = Query(
        None,
        max_length=64,
        description="The brewer's time zone, for the day of a brew date; defaults to UTC",
    ),
    db: Session = Depends(get_db),
):
    """Change a task. A new day for Brew Day, Keg Day or Ready to Drink is the
    batch's own date too (#393); 409 for a brew or a packaging that has happened.
    """
    task = (
        db.query(BatchTask)
        .filter(BatchTask.batch_id == batch_id, BatchTask.id == task_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    before = task.scheduled_date
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    if task.scheduled_date != before:
        _move_own_date(db, task, tz)
    task.updated_at = utc_now()
    db.commit()
    db.refresh(task)
    return task


@router.delete("/batches/{batch_id}/tasks/{task_id}", status_code=204)
def delete_task(batch_id: int, task_id: int, db: Session = Depends(get_db)):
    task = (
        db.query(BatchTask)
        .filter(BatchTask.batch_id == batch_id, BatchTask.id == task_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()


@router.put("/batches/{batch_id}/tasks/reorder", response_model=List[TaskOut])
def reorder_tasks(batch_id: int, body: ReorderRequest, db: Session = Depends(get_db)):
    _get_batch_or_404(batch_id, db)
    for idx, task_id in enumerate(body.ordered_ids):
        db.query(BatchTask).filter(
            BatchTask.id == task_id, BatchTask.batch_id == batch_id
        ).update({"sort_order": idx, "updated_at": utc_now()})
    db.commit()
    return (
        db.query(BatchTask)
        .filter(BatchTask.batch_id == batch_id)
        .order_by(BatchTask.sort_order, BatchTask.id)
        .all()
    )
