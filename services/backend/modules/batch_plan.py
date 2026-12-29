"""The fermentation plan a batch keeps (#359).

A batch follows its fermentation profile until it has started. From then on a
change to the profile is for the next brew: just before the first one, the
batches that have started get a copy of the profile as it was
(``batches.fermentation_plan``), and keep it when the profile is deleted.
Without a copy the profile has not changed since, and is the plan.

``plan_of`` is what everything that needs a batch's plan reads: the copy or
the profile, with the same attributes. The brewer can have the changed profile
for this beer too (``POST /batches/{id}/fermentation/plan/take-over``), which
drops the copy. Nothing here commits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import Database.Models as models
from modules.device_quiet import FINISHED_STATUSES

#: Not started yet: still on the profile as it is.
_BEFORE_FERMENTING = ("planning", "brewing")

_TEXTS = ("name", "step_type", "notes")
_NUMBERS = ("temperature", "duration_days", "ramp_days", "pressure_psi")


@dataclass(eq=False)
class OwnStep:
    """A step of a copy, read like a ``FermentationSteps`` row."""

    step_order: int
    profile: "OwnPlan" = field(repr=False)
    name: Optional[str] = None
    step_type: Optional[str] = None
    notes: Optional[str] = None
    temperature: Optional[float] = None
    duration_days: Optional[float] = None
    ramp_days: Optional[float] = None
    pressure_psi: Optional[float] = None


@dataclass(eq=False)
class OwnPlan:
    """A copy, read like a ``FermentationProfiles`` row."""

    id: int
    name: str
    is_pressurized: Optional[bool]
    steps: List[OwnStep] = field(default_factory=list)


def _copy_of(profile: Any) -> dict:
    steps = sorted(profile.steps, key=lambda s: (s.step_order or 0, getattr(s, "id", 0) or 0))
    return {
        "id": profile.id,
        "name": profile.name,
        "is_pressurized": profile.is_pressurized,
        "steps": [
            {
                "step_order": step.step_order or 0,
                **{key: getattr(step, key) for key in _TEXTS},
                **{
                    key: None if getattr(step, key) is None else float(getattr(step, key))
                    for key in _NUMBERS
                },
            }
            for step in steps
        ],
    }


def plan_of(batch: Any) -> Optional[Any]:
    """The batch's own copy, else its profile, else None."""
    copy = batch.fermentation_plan
    if not copy:
        return batch.fermentation_profile
    plan = OwnPlan(id=copy["id"], name=copy["name"], is_pressurized=copy.get("is_pressurized"))
    plan.steps = [OwnStep(profile=plan, **step) for step in copy.get("steps") or []]
    return plan


def keep_for_started(db: Session, profile: "models.FermentationProfiles") -> None:
    """Call it before ``profile`` or its steps change or go."""
    batches = (
        db.query(models.Batches)
        .filter(
            models.Batches.fermentation_profile_id == profile.id,
            models.Batches.fermentation_plan.is_(None),
            or_(
                models.Batches.fermentation_started_at.isnot(None),
                func.coalesce(models.Batches.status, "planning").notin_(_BEFORE_FERMENTING),
            ),
        )
        .all()
    )
    for batch in batches:
        batch.fermentation_plan = _copy_of(profile)


def _what_counts(copy: dict) -> tuple:
    """A plan without what makes no difference to it: names of the profile, the
    numbers of its steps, and pressures that are switched off (#363)."""
    pressurized = copy.get("is_pressurized") is not False
    return tuple(
        tuple(step.get(key) for key in _TEXTS)
        + tuple(step.get(key) or 0 for key in ("duration_days", "ramp_days"))
        + (step.get("temperature"), step.get("pressure_psi") if pressurized else None)
        for step in copy.get("steps") or []
    )


def profile_changed(batch: Any) -> bool:
    """The profile is another plan now than the one this beer keeps.

    Not said of a finished beer: there is nothing left to change its plan for.
    """
    profile = batch.fermentation_profile
    if not batch.fermentation_plan or profile is None or batch.status in FINISHED_STATUSES:
        return False
    return _what_counts(batch.fermentation_plan) != _what_counts(_copy_of(profile))
