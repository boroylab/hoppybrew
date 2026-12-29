"""Tell the brewer when a hydrometer assigned to a batch stops reporting.

**When is a device quiet?** When its last reading is older than three of its
own reporting intervals -- the iSpindel sends ``interval`` (seconds) with every
reading, and the latest one is read back from ``fermentation_readings.raw``.
A device that never said gets 60 minutes. A floor of 10 minutes keeps a device
set to report every minute from paging anybody over one dropped Wi-Fi packet.

**Once per silence.** The dedupe key is the device *and its last-seen time*, so
one silence is one notification however many times the check runs, and the next
reading re-arms it by itself: a later silence has a different last-seen time.
A message that could not be sent does not count: the Wi-Fi that went down with
the device usually takes the way out with it, so the next check tries again. One
that got out, but whose answer did not come in time, does count (#435).

**Only a device that was heard.** A hydrometer put on the next batch while it is
still switched off has not stopped: until it reports there once, its silence is
the one after the beer before (#399).

**Only while HoppyBrew listened.** What it could not hear while it was off is no
silence of the device: the time counts from the start of this check (#455).

**Who is told?** The owner of the batch the device is assigned to (the NULL-user
settings row on an install with auth off). Devices on a batch that is complete
or archived are left alone -- a forgotten assignment is not an emergency.

**What runs it?** HoppyBrew has no scheduler, and adding one (APScheduler,
Celery beat, a cron container) is more moving parts than one query every five
minutes needs. So the API process runs :func:`watch_forever` as an asyncio task
started from the lifespan and cancelled at shutdown. The query and the HTTP call
run in a worker thread (``asyncio.to_thread``) so the event loop never waits on
them. The task is not started under ``TESTING=1``; tests call
:func:`check_quiet_devices` directly with a ``now``. The container runs a single
uvicorn worker, and if that ever changes, the dedupe key still makes a second
copy of the loop harmless.

The cost when nobody uses ntfy: one indexed query every five minutes, which
returns devices only if a device is assigned to a batch, and then one settings
lookup that finds nothing.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import SOURCE_DEVICE
from database import get_session_local
from logger_config import get_logger
from modules import ntfy_notify
from modules.readings_that_count import counted_until

logger = get_logger(__name__)

CHECK_EVERY_SECONDS = 300
DEFAULT_QUIET_AFTER = timedelta(minutes=60)
QUIET_FLOOR = timedelta(minutes=10)
INTERVAL_MULTIPLIER = 3
FINISHED_STATUSES = ("complete", "archived")

#: When this process started to listen; None where no watch runs.
_listening_since: Optional[datetime] = None


def _aware(value: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything here is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def reported_interval(db: Session, device_id: int) -> Optional[int]:
    """The ``interval`` (seconds) the device sent with its latest reading.

    Its own: one typed in for the same fermenter carries no interval.
    """
    reading = (
        db.query(models.FermentationReadings)
        .filter(
            models.FermentationReadings.device_id == device_id,
            models.FermentationReadings.source == SOURCE_DEVICE,
            models.FermentationReadings.timestamp <= counted_until(),
        )
        .order_by(models.FermentationReadings.timestamp.desc())
        .first()
    )
    raw = reading.raw if reading is not None else None
    if not isinstance(raw, dict):
        return None
    try:
        interval = int(raw.get("interval"))
    except (TypeError, ValueError):
        return None
    return interval if interval > 0 else None


def quiet_after(interval_seconds: Optional[int]) -> timedelta:
    if not interval_seconds:
        return DEFAULT_QUIET_AFTER
    return max(timedelta(seconds=interval_seconds * INTERVAL_MULTIPLIER), QUIET_FLOOR)


def reported_here(device: models.Device) -> bool:
    """Has the device reported since it was put on the batch it is on now?

    One without a recorded assignment is judged by its last contact alone.
    """
    if device.last_seen_at is None:
        return False
    since = [
        _aware(row.assigned_at)
        for row in device.assignments
        if row.unassigned_at is None and row.batch_id == device.batch_id
    ]
    return not since or _aware(device.last_seen_at) >= max(since)


def _fmt_ago(delta: timedelta) -> str:
    minutes = int(delta.total_seconds() // 60)
    if minutes < 120:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"


def check_quiet_devices(db: Session, now: Optional[datetime] = None) -> List[str]:
    """Notify about every newly quiet device. Returns the dedupe keys sent."""
    now = _aware(now or datetime.now(timezone.utc))
    sent: List[str] = []

    devices = (
        db.query(models.Device)
        .filter(models.Device.batch_id.isnot(None))
        .filter(models.Device.last_seen_at.isnot(None))
        .filter(models.Device.is_active.isnot(False))
        .all()
    )
    for device in devices:
        if not reported_here(device):
            continue
        last_seen = _aware(device.last_seen_at)
        silent_for = now - last_seen
        unheard_for = now - max(last_seen, _listening_since or last_seen)
        if unheard_for <= quiet_after(reported_interval(db, device.id)):
            continue

        batch = db.get(models.Batches, device.batch_id)
        if batch is None or (batch.status or "") in FINISHED_STATUSES:
            continue

        settings = ntfy_notify.settings_for(db, batch.owner_id)
        if not ntfy_notify.event_enabled(settings, ntfy_notify.DEVICE_QUIET):
            continue
        if not ntfy_notify.may_be_told(db, settings):
            continue

        key = f"device-quiet:d{device.id}:{last_seen.isoformat()}"
        entry = ntfy_notify.claim_once(
            db,
            key,
            event=ntfy_notify.DEVICE_QUIET,
            user_id=batch.owner_id,
            batch_id=batch.id,
        )
        if entry is None:
            continue

        ok, detail = ntfy_notify.send_event(
            db,
            settings,
            ntfy_notify.DEVICE_QUIET,
            title=f"{device.name} stopped reporting",
            message=(
                f"No reading from {device.name} for {_fmt_ago(silent_for)} "
                f"({batch.batch_name}). Check the battery and the Wi-Fi."
            ),
            click=ntfy_notify.click_url(settings, f"/batches/{batch.id}"),
            log_entry=entry,
        )
        if ok:
            sent.append(key)
        elif not ntfy_notify.may_have_arrived(detail):
            ntfy_notify.release(db, entry)
    return sent


def run_check_once() -> List[str]:
    """One pass with its own session (called from the worker thread)."""
    session_local = get_session_local()
    with session_local() as db:
        return check_quiet_devices(db)


async def watch_forever(every_seconds: int = CHECK_EVERY_SECONDS) -> None:
    """Run the check every ``every_seconds`` until cancelled.

    One failed pass (database restarting, say) is logged and the loop carries
    on; it must never take the API down with it.
    """
    while True:
        await asyncio.sleep(every_seconds)
        try:
            await asyncio.to_thread(run_check_once)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("device-quiet check failed (%s)", type(exc).__name__)


def start_watch() -> Optional["asyncio.Task[None]"]:
    """Start the background loop, except under ``TESTING=1``."""
    if os.getenv("TESTING") == "1":
        return None
    global _listening_since
    _listening_since = datetime.now(timezone.utc)
    return asyncio.create_task(watch_forever(), name="device-quiet-watch")


async def stop_watch(task: Optional["asyncio.Task[None]"]) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
