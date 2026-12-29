"""The days of a batch: the one place that decides them (#241).

The calendar, the batch timeline, the exported calendar file and the
dashboard's "Next up" each worked out their own, mostly a fixed number of days
after the brew date: a cider got a dry hop on day 5, and a beer packaged on the
18th a cold crash on the 20th. Now each day comes from the first of these that
has one:

1. what is **recorded** on the batch (brew date, packaging date or its plan,
   ready to drink);
2. the batch's own **tasks**;
3. an **estimate**: the batch's fermentation profile, or how long the recipe
   ferments, and for a dry hop how many days the hops stay in. An estimate says
   so (``estimated``), and is only made for a batch that is not packaged yet.

With none of the three there is no day: nothing is counted from the brew date
alone. A finished batch has nothing to come, and one that moved on has not what
lies behind it (``task_behind``).

Pure functions on plain data; ``api/endpoints/batch_dates.py`` loads it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from modules import beverage_types, fermentation_plan

BREW, DRY_HOP, COLD_CRASH, PACKAGE, READY = (
    "brew_day", "dry_hop", "cold_crash", "keg_day", "ready",
)
#: A task that is none of the five.
TASK = "task"
#: What a day without a task of its own is called.
TITLES = {
    BREW: "Brew Day",
    DRY_HOP: "Dry Hop",
    COLD_CRASH: "Cold Crash",
    PACKAGE: "Package / Keg",
    READY: "Ready to Drink",
}
#: A drink that is not brewed from wort has its must day then, as in the app's
#: calendar (``lib/beverageTypes.ts``).
MUST_DAY = "Must day"

FINISHED = frozenset({"complete", "archived"})
#: The beer is still in the fermenter, or not brewed: its days can be estimated.
NOT_PACKAGED = frozenset({"planning", "brewing", "fermenting"})
CONDITIONING = frozenset({"conditioning", "packaging"})


@dataclass
class Task:
    id: int
    batch_id: int
    title: str
    scheduled_date: Optional[date]
    completed: bool = False
    is_milestone: bool = False
    milestone_type: Optional[str] = None
    # How long it runs: the default schedule's Conditioning is 14 days.
    duration_days: Optional[float] = None


# What a batch has behind it, by the milestones and the default schedule's plain
# tasks (``composables/batchSchedule.ts``) that belong to it. Nobody ticks these
# off as well as moving the batch on, and a beer in kegs cannot be cold crashed
# late. Any other task ("Cleanup Day", the brewer's own) is still work to do.
_BREWED = frozenset(
    {"brew_day", "preparation day", "sanitation & cleaning", "water collection", "brew day"}
)
_PACKAGED = _BREWED | {
    "dry_hop",
    "cold_crash",
    "keg_day",
    "dry hop",
    "cold crash",
    "kegging prep",
    "kegging day",
}
_BEHIND: Dict[str, frozenset] = {"fermenting": _BREWED, "conditioning": _PACKAGED}


def task_behind(task: Task, status: Optional[str]) -> bool:
    """Whether the batch's status says this task's part of the brew is over."""
    behind = _BEHIND.get((status or "").lower(), frozenset())
    return (task.milestone_type or task.title.strip().lower()) in behind


@dataclass
class BatchFacts:
    """What is known of a batch, days on the brewer's calendar."""

    id: int
    status: str
    beverage_type: Optional[str] = None
    brew_date: Optional[date] = None
    fermentation_started: Optional[date] = None
    conditioning_started: Optional[date] = None
    planned_packaging_date: Optional[date] = None
    packaging_date: Optional[date] = None
    ready_to_drink_date: Optional[date] = None
    # The fermentation profile's steps, rows or dicts.
    profile_steps: Sequence[Any] = ()
    # How long the recipe says it ferments.
    fermentation_days: Optional[float] = None
    # Of each dry-hop addition, how many days it stays in; None where not said.
    dry_hop_days: Sequence[Optional[float]] = ()


@dataclass
class BatchDay:
    batch_id: int
    #: One of the five milestones, or ``TASK``.
    type: str
    date: date
    title: str
    task: Optional[Task] = None
    estimated: bool = False
    #: On the batch itself: it happened, whether or not a task was ticked.
    recorded: bool = False
    #: How long it lasts, where that is known.
    days: Optional[int] = None

    @property
    def done(self) -> bool:
        return self.task is not None and self.task.completed


@dataclass
class Phase:
    """A stretch of the timeline; ``end`` is the day after its last."""

    key: str
    start: date
    end: Optional[date] = None  # None: not known, or still going on
    estimated: bool = False
    current: bool = False


@dataclass
class BatchDays:
    dates: List[BatchDay] = field(default_factory=list)
    phases: List[Phase] = field(default_factory=list)


def leading_task(tasks: Iterable[Task], kind: str) -> Optional[Task]:
    """The task that stands for the batch's own date of a kind; a second one is
    a task like any other. The milestone the packaging form keeps comes first."""
    own = [task for task in tasks if _kind(task) == kind]
    return min(own, key=lambda t: t.milestone_type != kind, default=None)


def _kind(task: Task) -> str:
    if task.milestone_type in TITLES:
        return task.milestone_type
    title = task.title.strip().lower()
    return next((kind for kind, name in TITLES.items() if name.lower() == title), TASK)


def as_it_stands(facts: BatchFacts, tasks: Iterable[Task]) -> Tuple[BatchFacts, List[Task]]:
    """The batch without a packaging that was taken back (#411).

    A batch moved back to fermentation keeps its packaging record, for when it
    is packaged again. Until then none of those days announces anything: not
    the record's own, nor the plan it had met, nor the two milestones that were
    pointed at them (``batch_service.upsert_milestone``).
    """
    tasks = list(tasks)
    if facts.status not in NOT_PACKAGED:
        return facts, tasks
    packaged, planned = facts.packaging_date, facts.planned_packaging_date
    gone = [
        lead for kind, day in ((PACKAGE, packaged), (READY, facts.ready_to_drink_date))
        if day is not None
        and (lead := leading_task(tasks, kind)) is not None
        and lead.scheduled_date == day
    ]
    met = packaged is not None and planned is not None and planned <= packaged
    return replace(
        facts, conditioning_started=None, packaging_date=None, ready_to_drink_date=None,
        planned_packaging_date=None if met else planned,
    ), [task for task in tasks if task not in gone]


# --- the estimates ------------------------------------------------------------

_DRY_HOP_STEP = re.compile(r"dry.?hop", re.IGNORECASE)
_CRASH_STEP = re.compile(r"cold.?crash", re.IGNORECASE)
_PACKAGE_STEP = re.compile(r"\b(keg|bottl|packag|carbonat)", re.IGNORECASE)


@dataclass
class _Estimates:
    dry_hop: Optional[date] = None
    cold_crash: Optional[date] = None
    cold_crash_days: Optional[int] = None
    package: Optional[date] = None


def _estimates(facts: BatchFacts, today: date) -> _Estimates:
    """What the profile or the recipe says, counted from the pitch or brew day."""
    found = _Estimates()
    start = facts.fermentation_started or facts.brew_date
    if start is None or facts.status not in NOT_PACKAGED:
        return found
    if facts.status == "planning" and start < today:
        # The brew day passed without a brew: nothing follows from it.
        return found

    plan = fermentation_plan.lay_out(
        facts.profile_steps, datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
    )
    if plan and plan[-1].end > plan[0].start:
        found.package = plan[-1].end.date()
        for step in plan:
            if step.step_type == COLD_CRASH or _CRASH_STEP.search(step.name):
                if found.cold_crash is None:
                    found.cold_crash = step.start.date()
                    found.cold_crash_days = math.ceil(step.total_days) or None
            elif _DRY_HOP_STEP.search(step.name):
                found.dry_hop = found.dry_hop or step.start.date()
            elif step.index and _PACKAGE_STEP.search(step.name):
                found.package = step.start.date()
                break
    elif facts.fermentation_days and facts.fermentation_days > 0:
        found.package = start + timedelta(days=math.ceil(facts.fermentation_days))
    # Not packaged by then, so that is not the day.
    if found.package is not None and found.package < today:
        found.package = None
    return found


def _dry_hop_estimates(
    facts: BatchFacts, step: Optional[date], out: Optional[date]
) -> List[date]:
    """The day of each dry hop: the profile's step, or so many days before the
    hops come out, at the cold crash or the packaging."""
    if not facts.dry_hop_days:
        return []
    if step is not None:
        return [step]
    if out is None:
        return []
    earliest = facts.fermentation_started or facts.brew_date
    return sorted(
        {
            max(out - timedelta(days=round(days)), earliest)
            for days in facts.dry_hop_days
            if days and days > 0
        }
    )


# --- the days -----------------------------------------------------------------


def _own(facts: BatchFacts, tasks: Sequence[Task], kind: str) -> List[BatchDay]:
    return [
        BatchDay(
            facts.id, kind, t.scheduled_date, t.title, task=t,
            days=math.ceil(t.duration_days) if t.duration_days else None,
        )
        for t in tasks
        if t.scheduled_date is not None
    ]


def _days(facts: BatchFacts, tasks: Iterable[Task], today: date) -> List[BatchDay]:
    of_kind: Dict[str, List[Task]] = {}
    for task in tasks:
        of_kind.setdefault(_kind(task), []).append(task)

    # One day each. The batch's own date is the truth, and its task may have
    # stayed behind (#240); a second task of the kind is a task like any other.
    single: Dict[str, Optional[BatchDay]] = {}
    others = list(of_kind.get(TASK, []))
    recorded = {
        BREW: facts.brew_date,
        PACKAGE: facts.packaging_date or facts.planned_packaging_date,
        READY: facts.ready_to_drink_date,
    }
    for kind, on_batch in recorded.items():
        # The milestone the packaging form keeps is the first one.
        own = sorted(of_kind.get(kind, []), key=lambda t: t.milestone_type != kind)
        if on_batch is not None:
            first = own[0] if own else None
            title = first.title if first else TITLES[kind]
            if title == TITLES[BREW] and not beverage_types.is_wort_based(facts.beverage_type):
                title = MUST_DAY  # whatever its task is still called
            single[kind] = BatchDay(
                facts.id, kind, on_batch, title,
                task=first, recorded=kind != PACKAGE or facts.packaging_date is not None,
            )
            others += own[1:]
        else:
            dated = _own(facts, own, kind)
            single[kind] = dated[0] if dated else None
            others += [day.task for day in dated[1:]]

    guess = _estimates(facts, today)

    def estimate(kind: str, day: Optional[date], days: Optional[int] = None) -> List[BatchDay]:
        if day is None:
            return []
        return [BatchDay(facts.id, kind, day, TITLES[kind], estimated=True, days=days)]

    if single[PACKAGE] is None:
        single[PACKAGE] = next(iter(estimate(PACKAGE, guess.package)), None)
    packaged = single[PACKAGE].date if single[PACKAGE] else None

    crashes = _own(facts, of_kind.get(COLD_CRASH, []), COLD_CRASH)
    if not of_kind.get(COLD_CRASH):
        if guess.cold_crash and (packaged is None or guess.cold_crash < packaged):
            crashes = estimate(COLD_CRASH, guess.cold_crash, guess.cold_crash_days)
    dry_hops = _own(facts, of_kind.get(DRY_HOP, []), DRY_HOP)
    if not of_kind.get(DRY_HOP) and facts.status in NOT_PACKAGED:
        out = min((day.date for day in crashes), default=packaged)
        step = guess.dry_hop
        if step is not None and packaged is not None and step >= packaged:
            step = None
        # An estimate needs a brew day ahead, or a brew that happened.
        if facts.status != "planning" or (facts.brew_date and facts.brew_date >= today):
            for day in _dry_hop_estimates(facts, step, out):
                dry_hops += estimate(DRY_HOP, day)

    steps = [single[BREW], *dry_hops, *crashes, single[PACKAGE], single[READY]]
    return [day for day in steps if day is not None] + _own(facts, others, TASK)


def _over(day: BatchDay, facts: BatchFacts, today: date) -> bool:
    """A day that will not come any more."""
    if facts.status in FINISHED:
        open_task = not day.done and not day.recorded
        return day.date > today or (open_task and day.date == today)
    if day.done or day.recorded or day.task is None:
        return False
    if not task_behind(day.task, facts.status):
        return False
    return day.date >= today or (
        facts.packaging_date is not None and day.date > facts.packaging_date
    )


# --- the phases ---------------------------------------------------------------


def _phases(facts: BatchFacts, days: Sequence[BatchDay], today: date) -> List[Phase]:
    """The stretches between those days. One with no known end is only there
    when the batch is in it, or when it is known to have begun."""
    if facts.brew_date is None:
        return []
    first: Dict[str, BatchDay] = {}
    for day in days:
        first.setdefault(day.type, day)
    package, ready = first.get(PACKAGE), first.get(READY)

    phases = [
        Phase(
            "brew", facts.brew_date, facts.brew_date + timedelta(days=1),
            current=facts.status == "brewing",
        )
    ]
    out = facts.conditioning_started or (package.date if package else None)
    pitched = facts.fermentation_started or facts.brew_date
    if out is not None and pitched > out and facts.status not in NOT_PACKAGED:
        # The day the button was pressed, for a brew entered afterwards (#315).
        pitched = facts.brew_date
    out_guessed = facts.conditioning_started is None and package is not None and package.estimated

    crash = first.get(COLD_CRASH)
    if crash is not None and (crash.date < pitched or (out is not None and crash.date >= out)):
        crash = None

    fermenting = facts.status == "fermenting"
    crashing = fermenting and crash is not None and crash.date <= today
    in_fermenter = fermenting and not crashing
    end = crash.date if crash else out
    if in_fermenter and end is not None and end <= today:
        end = None  # it is still in there
    if (end is not None and end > pitched) or in_fermenter:
        guessed = end is not None and (crash.estimated if crash else out_guessed)
        phases.append(Phase("fermentation", pitched, end, guessed, in_fermenter))
    if crash is not None:
        end = out or crash.date + timedelta(days=crash.days or 1)
        if crashing and end <= today:
            end = None
        phases.append(
            Phase("cold_crash", crash.date, end, crash.estimated or out_guessed, crashing)
        )

    conditioning = facts.status in CONDITIONING
    is_ready = conditioning and ready is not None and ready.date <= today
    if out is not None and not (fermenting and out < today):
        end = ready.date if ready is not None and ready.date > out else None
        phases.append(
            Phase("conditioning", out, end, out_guessed, conditioning and not is_ready)
        )
    if ready is not None:
        phases.append(
            Phase("ready", ready.date, ready.date + timedelta(days=1), current=is_ready)
        )
    if facts.status in FINISHED:
        phases = [phase for phase in phases if phase.start <= today]
    return phases


def batch_days(facts: BatchFacts, tasks: Iterable[Task], today: date) -> BatchDays:
    """A batch's days and the phases between them, seen from ``today``."""
    facts, tasks = as_it_stands(facts, tasks)
    days = [day for day in _days(facts, tasks, today) if not _over(day, facts, today)]
    return BatchDays(days, _phases(facts, days, today))
