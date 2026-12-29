"""The brew-day alarms on the brewer's phone, sent by the server (#213).

The open brew-day page rings by itself and passes each alarm on
(``POST /batches/{id}/notifications/alarm``). But a phone that locks its screen
pauses the page, and a closed page does nothing: exactly when an alarm is
needed. The start of the mash and of the boil is saved with the batch, so this
module works out the same alarms from the same figures and sends them on time.

**The same alarms as the page.** :func:`running_alarms` is the server's copy of the
sums in ``composables/useBrewDayAlarms.ts``, ``useBrewDayBoil.ts`` and
``brewDayMash.ts``. ``tests/fixtures/brew_day_alarms_contract.json`` holds both
to the same moments and the same words, in the language of the page the timer
was started on (``alarmLanguage`` in ``brew_day_state``).

**Once each.** Page and server claim the same key in ``notification_log``
(:func:`ntfy_notify.alarm_key`), so whichever is first sends it, and a restart
does not send it again. A message that surely did not get out gives its claim
back and is tried again every minute, for as long as it is of use.

**After a restart** an alarm that came due in the meantime is still sent, and
says how long ago that was. One older than ``SEND_FOR`` is not: the brewer has
moved on.

**Who is told?** The owner of the batch, like ``modules/device_quiet``, whose
asyncio loop this one is a copy of. With nobody using ntfy it costs one small
query every ``CHECK_EVERY_SECONDS``.
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.notifications import NotificationSettings
from Database.timestamps import utc_now
from database import get_session_local
from logger_config import get_logger
from modules import ntfy_notify
from modules.addition_units import amount_text, unit_of
from utils.spa import said_in

logger = get_logger(__name__)

CHECK_EVERY_SECONDS = 10
SEND_FOR = timedelta(minutes=30)
SAY_LATE_FROM = timedelta(minutes=2)
RETRY_AFTER = timedelta(minutes=1)
# A timer that was started earlier than this has no alarm left to send.
LONGEST_BREW_DAY = timedelta(days=1)

# Nothing ends the boil's timer: a batch that went on to fermentation, because the
# boil was cut short, has no use for "Boil complete".
BREW_DAY_STATUSES = ("planning", "brewing")

# As in composables/brewDay.ts.
SPARGE_HEAT_DEFAULT_MIN = 45
RAMP_TO_BOIL_TEMP = 100
# Degrees a minute, for a step without a ramp time, as planning counts it (#322).
MASH_RAMP_C_PER_MIN = 1
DEFAULT_BOIL_MIN = 60

LATE = "This was due {0} min ago."
NO_AMOUNT = "no amount"


@dataclass(frozen=True)
class Alarm:
    key: str
    after_min: float  # minutes after its timer was started
    title: str
    title_params: Tuple[Any, ...] = ()
    body: str = ""
    body_params: Tuple[Any, ...] = ()


#: The app's languages that write 1.5 as 1,5 (``decimalMark`` in lib/numbers.ts).
DECIMAL_COMMA = ("sk", "cs")


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _shown(value: float) -> str:
    """A number as the page writes it: 60, not 60.0."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _hop_amount(hop: Any) -> str:
    if hop.amount is None:
        return NO_AMOUNT
    # To 0.1 g, as ``shownAmount`` in lib/amountText.ts: a scaled batch holds the exact amount.
    exact = float(hop.amount)
    return f"{_shown(math.floor(exact * 10 + 0.5) / 10 or round(exact, 3))} g"


def _misc_amount(misc: Any) -> str:
    if misc.amount is None:
        return NO_AMOUNT
    unit = unit_of(misc)
    return amount_text(misc.amount, unit) if unit else _shown(round(misc.amount, 3))


def mash_alarms(steps: Sequence[Any], heat_profile: Any, state: Dict[str, Any]) -> List[Alarm]:
    learned = (heat_profile or {}).get("ramps") if isinstance(heat_profile, dict) else None
    learned = learned if isinstance(learned, dict) else {}
    alarms: List[Alarm] = []
    if any(
        step.step_time is None and (_number(step.step_temp) or 0) < RAMP_TO_BOIL_TEMP
        for step in steps
    ):
        # Nobody said how long that step takes, so the end is not known.
        return alarms

    planned_end = 0.0
    before = None
    for step in steps:
        temperature = _number(step.step_temp) or 0
        came_from, before = before, temperature or before
        if temperature >= RAMP_TO_BOIL_TEMP:
            continue
        # Learned on the way up from another rest: nothing to add where the mash starts (#333).
        ramp = learned.get(_shown(temperature)) if came_from else None
        ramp = _number(ramp.get("avgMin")) if isinstance(ramp, dict) else None
        if ramp is None:
            ramp = _number(step.ramp_time)
        if ramp is None:
            # From the step before; the mash starts at its first step.
            climb = abs(temperature - came_from) if came_from and temperature else 0
            ramp = climb / MASH_RAMP_C_PER_MIN
        planned_end += (_number(step.step_time) or 0) + ramp
    # "off" is an emptied box: no number, so no reminder. Nothing saved is the usual time.
    lead = state.get("spargeHeatMinutes")
    lead = SPARGE_HEAT_DEFAULT_MIN if lead is None else _number(lead)
    if lead and lead > 0 and planned_end > 0:
        alarms.append(
            Alarm(
                "mash:sparge-heat",
                max(0.0, planned_end - lead),
                "Start heating sparge water",
                body="Sparge in about {0} min — switch on the sparge kettle now.",
                body_params=(_shown(lead),),
            )
        )

    # The timer runs on while the kettle heats, so the ramps count here as well.
    if planned_end > 0:
        alarms.append(
            Alarm(
                "mash:complete",
                planned_end,
                "Mash complete",
                body="{0} min reached — time to mash out.",
                body_params=(math.floor(planned_end + 0.5),),
            )
        )
    return alarms


def boil_alarms(boil_time: Any, hops: Sequence[Any], miscs: Sequence[Any]) -> List[Alarm]:
    boil = _number(boil_time)
    if boil is None or boil < 0:
        boil = DEFAULT_BOIL_MIN
    if boil == 0:
        return []  # Not boiled: there is no moment "10 min remaining" either.
    additions: List[Tuple[str, Any, str]] = []
    for hop in hops:
        use = (hop.use or "").lower()
        not_boiled = ("dry", "whirlpool", "aroma", "hopstand", "hop stand", "flame", "mash")
        first_wort = ("firstwort", "first wort", "fwh")
        if not any(word in use for word in not_boiled + first_wort):
            additions.append((f"hop-{hop.id}", hop, _hop_amount(hop)))
    for misc in miscs:
        if (misc.use or "").lower() == "boil":
            additions.append((f"misc-{misc.id}", misc, _misc_amount(misc)))

    alarms: List[Alarm] = []
    for key, line, amount in additions:
        left = _number(line.time)
        # Without a time nobody knows when it is due.
        if left is None or left < 0:
            continue
        alarms.append(
            Alarm(
                f"boil:{key}",
                max(0.0, boil - left),
                "Add {0}",
                (line.name or "",),
                "{0}, at {1} min remaining.",
                (amount, _shown(left)),
            )
        )
    alarms.append(
        Alarm(
            "boil:complete",
            boil,
            "Boil complete",
            body="{0} min reached — flame out.",
            body_params=(_shown(boil),),
        )
    )
    return sorted(alarms, key=lambda alarm: alarm.after_min)


def is_ticked(batch: Any, key: str) -> bool:
    """Whether the brewer has ticked the addition an alarm asks for: it is in already (#429)."""
    state = batch.brew_day_state if isinstance(batch.brew_day_state, dict) else {}
    done = state.get("boilAdditionsDone")
    return isinstance(done, dict) and bool(done.get(key.removeprefix("boil:")))


def running_alarms(db: Session, batch: Any) -> Tuple[Any, List[Alarm]]:
    """The start of the timer that counts now, and its alarms.

    Once the wort boils, nobody mashes out.
    """
    state = batch.brew_day_state if isinstance(batch.brew_day_state, dict) else {}
    if state.get("boilStartedAt"):
        boil_time = batch.recipe.boil_time if batch.recipe else None
        return state["boilStartedAt"], boil_alarms(
            boil_time, batch.inventory_hops, batch.inventory_miscs
        )
    if state.get("mashStartedAt") and batch.mash_profile:
        # In the order the page shows them: a ramp is counted from the step before (#356).
        equipment = batch.equipment_profile
        heat_profile = equipment.heat_profile if equipment else None
        return state["mashStartedAt"], mash_alarms(batch.mash_profile.steps, heat_profile, state)
    return None, []


def _figure(language: Any, text: str) -> str:
    """An amount or a time as the page shows it: "6,5 ml" and "1 ks" in Slovak."""
    if language in DECIMAL_COMMA:
        text = re.sub(r"(?<=\d)\.(?=\d)", ",", text)
        number, _, word = text.partition(" ")
        if word in ("item", "items"):
            return f"{number} {said_in(language, word + '##count')}"
    return said_in(language, text)


def _started(run: Any) -> Optional[datetime]:
    try:
        started = datetime.fromisoformat(str(run).replace("Z", "+00:00"))
    except ValueError:
        return None
    return started if started.tzinfo else started.replace(tzinfo=timezone.utc)


#: When a message that did not get out may be tried again. Forgotten at a
#: restart, which then tries at once.
_retry_at: Dict[str, datetime] = {}


def _send(
    db: Session,
    settings: NotificationSettings,
    batch: Any,
    run: str,
    alarm: Alarm,
    late: timedelta,
    now: datetime,
) -> Optional[str]:
    event = ntfy_notify.event_for_alarm(alarm.key)
    if event is None or not ntfy_notify.event_enabled(settings, event):
        return None
    key = ntfy_notify.alarm_key(settings.user_id, batch.id, alarm.key, run)
    if _retry_at.get(key, now) > now or ntfy_notify.is_claimed(db, key):
        return None
    entry = ntfy_notify.claim_once(
        db, key, event=event, user_id=settings.user_id, batch_id=batch.id
    )
    if entry is None:
        return None

    language = batch.brew_day_state.get("alarmLanguage")
    figures = [_figure(language, str(figure)) for figure in alarm.body_params]
    lines = [said_in(language, alarm.body, figures), batch.batch_name]
    if late >= SAY_LATE_FROM:
        lines.insert(1, said_in(language, LATE, (int(late.total_seconds() // 60),)))
    ok, detail = ntfy_notify.send_event(
        db,
        settings,
        event,
        title=said_in(language, alarm.title, alarm.title_params),
        message="\n".join(lines),
        click=ntfy_notify.click_url(settings, f"/batches/{batch.id}"),
        log_entry=entry,
    )
    if ok:
        _retry_at.pop(key, None)
        return key
    if not ntfy_notify.may_have_arrived(detail):
        ntfy_notify.release(db, entry)
        _retry_at[key] = now + RETRY_AFTER
    return None


def send_due_alarms(db: Session, now: Optional[datetime] = None) -> List[str]:
    """Send every alarm that is due and was not sent yet. Returns their keys."""
    now = now or utc_now()
    for key in [key for key, at in _retry_at.items() if at < now - SEND_FOR]:
        del _retry_at[key]

    sent: List[str] = []
    everyone = db.query(NotificationSettings).filter(NotificationSettings.enabled.is_(True))
    for settings in everyone.all():
        if not (ntfy_notify.is_configured(settings) and ntfy_notify.may_be_told(db, settings)):
            continue
        batches = (
            db.query(models.Batches)
            .filter(models.Batches.owner_id == settings.user_id)
            .filter(models.Batches.updated_at >= now - LONGEST_BREW_DAY)
            .filter(models.Batches.status.in_(BREW_DAY_STATUSES))
            .all()
        )
        for batch in batches:
            run, alarms = running_alarms(db, batch)
            started = _started(run)
            if started is None:
                continue
            for alarm in alarms:
                late = now - started - timedelta(minutes=alarm.after_min)
                if timedelta(0) <= late <= SEND_FOR and not is_ticked(batch, alarm.key):
                    key = _send(db, settings, batch, run, alarm, late, now)
                    if key:
                        sent.append(key)
    return sent


def run_once() -> List[str]:
    """One pass with its own session (called from the loop's worker thread)."""
    session_local = get_session_local()
    with session_local() as db:
        return send_due_alarms(db)


async def watch_forever(every_seconds: int = CHECK_EVERY_SECONDS) -> None:
    """Look every ``every_seconds`` until cancelled; a failed pass is logged."""
    while True:
        try:
            await asyncio.to_thread(run_once)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("brew-day alarms: pass failed (%s)", type(exc).__name__)
        await asyncio.sleep(every_seconds)


def start_watch() -> Optional["asyncio.Task[None]"]:
    """Start the loop, except under ``TESTING=1``."""
    if os.getenv("TESTING") == "1":
        return None
    return asyncio.create_task(watch_forever(), name="brew-day-alarms")


async def stop_watch(task: Optional["asyncio.Task[None]"]) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
