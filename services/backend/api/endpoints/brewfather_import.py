import json
import logging

from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session

from api.endpoints.batch_dates import brewer_zone
from auth import owner_id_of, require_writer
from database import get_db
from Database.Models.users import Users
from modules.brewfather_importer import import_brewfather_export
from utils.upload_limits import brewfather_limit, read_upload_capped


logger = logging.getLogger(__name__)

router = APIRouter()


class BrewfatherImportResponse(BaseModel):
    message: str
    stats: dict


@router.post(
    "/imports/brewfather",
    response_model=BrewfatherImportResponse,
    summary="Import Brewfather export JSON",
)
async def import_brewfather(
    file: UploadFile = File(...),
    tz: Optional[str] = Form(
        None, max_length=64, description="The brewer's time zone, for the day of bottling"
    ),
    db: Session = Depends(get_db),
    current_user: Optional[Users] = Depends(require_writer),
):
    # In chunks: past MAX_BREWFATHER_UPLOAD_SIZE it is a 413 before the rest
    # is read (utils/upload_limits.py).
    raw = await read_upload_capped(file, brewfather_limit())
    # The owner is read here, in the request, rather than inside the threadpool
    # function: the signed-in user is a property of the request (#444).
    owner_id = owner_id_of(current_user)
    # JSON decode + import + DB writes run in a threadpool so this async handler
    # never blocks the event loop (#230).
    return await run_in_threadpool(_import_brewfather_sync, raw, db, owner_id, brewer_zone(tz))


def _import_brewfather_sync(
    raw: bytes, db: Session, owner_id: Optional[int] = None, zone: Optional[ZoneInfo] = None
) -> BrewfatherImportResponse:
    try:
        # With a byte order mark too: Notepad writes one.
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=400, detail="Provided file is not valid JSON"
        ) from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise HTTPException(
            status_code=400,
            detail="Provided file is not a Brewfather export",
        )

    try:
        stats = import_brewfather_export(db, payload, owner_id=owner_id, zone=zone)
        db.commit()
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError, DataError) as exc:
        # Something in it is not what an export has there: a word for a list, a
        # character no text can hold. All of it goes in, or nothing does.
        db.rollback()
        logger.exception("Brewfather import: the file could not be read")
        raise HTTPException(
            status_code=400,
            detail="This export is damaged or changed, so nothing was imported. Export it again.",
        ) from exc
    return BrewfatherImportResponse(
        message="Brewfather export imported successfully",
        stats=stats.as_dict(),
    )
