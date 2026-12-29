"""What was still running when HoppyBrew stopped is over when it starts (#218).

A refresh of the beer styles, a shop's price update and a sync of the video
library write "running" on their row and take it off when they end. A process
that is stopped in the middle, by an update for example, cannot do that, and
the page then waits for a run that nobody is working on.

One process serves the app, so at its start nothing can be running.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.Suppliers import ScraperLog
from Database.Models.video_library import VideoLibraryConfig
from Database.timestamps import utc_now
from logger_config import get_logger
from Services.scraper_orchestrator import close_stale_logs

logger = get_logger(__name__)

RESTARTED = "HoppyBrew was restarted in the middle of it."


def close_interrupted_runs(db: Session) -> int:
    """Mark them as ended, so each can be started again; commit. How many."""
    now = utc_now()
    refreshes = (
        db.query(models.BeerStyleRefreshRun)
        .filter(models.BeerStyleRefreshRun.status.in_(("queued", "running")))
        .all()
    )
    syncs = (
        db.query(VideoLibraryConfig).filter(VideoLibraryConfig.last_sync_status == "running").all()
    )
    for run in refreshes:
        run.status = "failed"
        run.error_message = RESTARTED
        run.finished_at = now
    for sync in syncs:
        sync.last_sync_status = "failed"
        sync.last_sync_detail = RESTARTED
        sync.last_sync_finished_at = now
    closed = len(refreshes) + len(syncs) + close_stale_logs(db.query(ScraperLog))
    db.commit()
    if closed:
        logger.info("%d run(s) were cut off when HoppyBrew stopped", closed)
    return closed
