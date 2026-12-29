"""``GET /batch-dates``: the days and phases of every batch (#241).

What the calendar, the batch timeline and the exported calendar file show. The
rules are in ``modules/batch_dates``, and the dashboard's "Next up" follows the
same ones.
"""

from datetime import date, datetime, timezone
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import utcnow
from database import get_db
from modules.batch_dates import NOT_PACKAGED, BatchFacts, Task, batch_days
from modules.batch_plan import plan_of
from modules.dashboard_summary import aware, brew_day
from modules.dry_hop_time import hop_time, is_dry_hop

router = APIRouter()


class BatchDayOut(BaseModel):
    type: str = Field(..., description="brew_day | dry_hop | cold_crash | keg_day | ready | task")
    date: date
    title: str
    task_id: Optional[int] = None
    done: bool = False
    estimated: bool = Field(False, description="Worked out from the profile or the recipe")


class BatchPhaseOut(BaseModel):
    key: str = Field(..., description="brew | fermentation | cold_crash | conditioning | ready")
    start: date
    end: Optional[date] = Field(None, description="The day after its last; null while not known")
    estimated: bool = False
    current: bool = False

    model_config = ConfigDict(from_attributes=True)


class BatchDaysOut(BaseModel):
    dates: List[BatchDayOut]
    phases: List[BatchPhaseOut]


def brewer_zone(name: Optional[str]) -> Optional[ZoneInfo]:
    """The browser's time zone; None (UTC) for one this server does not know."""
    try:
        return ZoneInfo(name) if name else None
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


def _pitch_day(started: Optional[datetime], zone: Optional[ZoneInfo]) -> Optional[date]:
    """The day the yeast went in: always a moment, so midnight UTC is one too."""
    return aware(started).astimezone(zone or timezone.utc).date() if started else None


def batch_facts(b, zone: Optional[ZoneInfo] = None) -> BatchFacts:
    facts = BatchFacts(
        id=b.id,
        status=(b.status or "").lower(),
        beverage_type=b.beverage_type,
        brew_date=brew_day(b.brew_date, zone),
        fermentation_started=_pitch_day(b.fermentation_started_at, zone),
        conditioning_started=b.conditioning_start_date,
        planned_packaging_date=b.planned_packaging_date,
        packaging_date=b.packaging_date,
        ready_to_drink_date=b.ready_to_drink_date,
    )
    # Only what is not packaged is estimated, and only that takes the reading.
    if facts.status in NOT_PACKAGED:
        profile, recipe = plan_of(b), b.recipe
        facts.profile_steps = list(profile.steps) if profile is not None else ()
        if recipe is not None and recipe.primary_age:
            facts.fermentation_days = sum(
                days or 0
                for days in (recipe.primary_age, recipe.secondary_age, recipe.tertiary_age)
            )
        facts.dry_hop_days = [hop_time(hop) for hop in b.inventory_hops if is_dry_hop(hop.use)]
    return facts


def tasks_by_batch(db: Session, batch_ids: Optional[Iterable[int]] = None) -> Dict[int, List[Task]]:
    """The tasks of these batches, or of all, as their list shows them."""
    query = db.query(models.BatchTask)
    if batch_ids is not None:
        query = query.filter(models.BatchTask.batch_id.in_(batch_ids))
    grouped: Dict[int, List[Task]] = {}
    for t in query.order_by(models.BatchTask.sort_order, models.BatchTask.id):
        grouped.setdefault(t.batch_id, []).append(
            Task(
                id=t.id,
                batch_id=t.batch_id,
                title=t.title or "",
                scheduled_date=t.scheduled_date,
                completed=t.completed_at is not None,
                is_milestone=bool(t.is_milestone),
                milestone_type=t.milestone_type,
                duration_days=t.duration_days,
            )
        )
    return grouped


@router.get(
    "/batch-dates",
    response_model=Dict[int, BatchDaysOut],
    summary="The days and phases of every batch, estimates marked",
)
def list_batch_dates(
    today: Optional[date] = Query(
        None,
        description="The brewer's local date (the browser sends it); defaults to the UTC date",
    ),
    tz: Optional[str] = Query(
        None,
        max_length=64,
        description="The brewer's time zone, for the day of a brew date; defaults to UTC",
    ),
    db: Session = Depends(get_db),
):
    today = today or utcnow().date()
    zone = brewer_zone(tz)
    tasks = tasks_by_batch(db)
    answer = {}
    for batch in db.query(models.Batches).all():
        found = batch_days(batch_facts(batch, zone), tasks.get(batch.id, []), today)
        answer[batch.id] = BatchDaysOut(
            dates=[
                BatchDayOut(
                    type=day.type, date=day.date, title=day.title, done=day.done,
                    task_id=day.task.id if day.task else None, estimated=day.estimated,
                )
                for day in found.dates
            ],
            phases=[BatchPhaseOut.model_validate(phase) for phase in found.phases],
        )
    return answer
