# api/endpoints/fermentation_readings.py

from contextlib import contextmanager
from datetime import datetime

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import get_db
import Database.Models as models
import Database.Schemas as schemas
from typing import Iterator, List, Literal, Optional
from Database.Models.fermentation_readings import SOURCE_DEVICE, SOURCE_MANUAL
from Database.timestamps import as_utc
from modules import must
from modules.batch_abv import after_the_boil, following_rows
from modules.brewing_calculations import calculate_abv, calculate_attenuation
from modules import batch_annotations
from modules import readings_that_count as counts
from modules.unit_conversions import is_plato_unit, sg_from
from logger_config import get_logger

router = APIRouter()

logger = get_logger(__name__)


@contextmanager
def _saving_reading(db: Session, batch) -> Iterator[None]:
    """Commit a new or changed reading; 409 when its fermenter has one at that time.

    One reading per device per second (the ingest idempotency index) also
    covers a manual reading filed under that device's fermenter. The saved ABV
    of a sweetened cider can rest on a reading, and follows it.
    """
    try:
        with following_rows(db, batch):
            yield
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That fermenter already has a reading at this exact time",
        ) from None


def _says_something(reading) -> bool:
    """A figure (0 is one) or a note. The page asks for the same."""
    figures = (reading.gravity, reading.temperature, reading.ph, reading.pressure_bar)
    return any(figure is not None for figure in figures) or bool((reading.notes or "").strip())


def _refuse_empty() -> None:
    raise HTTPException(status_code=422, detail="Enter at least one figure, or a note.")


@router.post(
    "/batches/{batch_id}/fermentation/readings",
    response_model=schemas.FermentationReading,
    status_code=201,
    tags=["fermentation"],
    summary="Add fermentation reading",
    response_description="The created fermentation reading",
)
def create_fermentation_reading(
    batch_id: int,
    reading: schemas.FermentationReadingCreate,
    db: Session = Depends(get_db),
):
    """
    Add a new fermentation reading to a batch.

    Records gravity, temperature, pH, and other fermentation metrics
    to track the progress of fermentation over time.

    This is the path a person types a hydrometer reading into, so the stored
    row is marked ``source='manual'``. Readings a device reports arrive at
    ``POST /api/ingest/*`` instead and are marked ``source='device'``; both are
    charted identically.

    One with no figure and no note is refused: it only makes a gap in the
    chart. What a device sends is never refused for that.

    ``device_id`` is optional and names the fermenter, not the instrument: a
    batch split across vessels has one sensor per vessel, and a pH taken by
    hand from vessel B belongs on vessel B's series. It must be a device
    currently assigned to this batch, so a reading cannot be filed under some
    other batch's sensor.
    """
    # Verify batch exists
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    if not _says_something(reading):
        _refuse_empty()

    if reading.device_id is not None:
        device = (
            db.query(models.Device).filter(models.Device.id == reading.device_id).first()
        )
        if device is None or device.batch_id != batch_id:
            raise HTTPException(
                status_code=422,
                detail="That fermenter's device is not assigned to this batch",
            )

    # Create the reading
    db_reading = models.FermentationReadings(
        batch_id=batch_id,
        timestamp=reading.timestamp,
        gravity=reading.gravity,
        temperature=reading.temperature,
        ph=reading.ph,
        pressure_bar=reading.pressure_bar,
        notes=reading.notes,
        source=SOURCE_MANUAL,
        device_id=reading.device_id,
    )

    with _saving_reading(db, batch):
        db.add(db_reading)
    db.refresh(db_reading)

    return db_reading


@router.get(
    "/batches/{batch_id}/fermentation/readings",
    response_model=List[schemas.FermentationReading],
    tags=["fermentation"],
    summary="Get all fermentation readings for a batch",
    response_description="List of fermentation readings ordered by timestamp",
)
def get_fermentation_readings(
    batch_id: int,
    source: Optional[Literal["manual", "device", "import"]] = Query(
        None, description="Only readings written this way"
    ),
    since: Optional[datetime] = Query(
        None,
        description="Only readings taken at or after this time (taken as UTC without a zone)",
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve the fermentation readings of a batch.

    Returns readings in chronological order (oldest to newest). All of them
    by default; ``source`` and ``since`` narrow the list, which is how the
    conditioning page asks for the readings typed in since the beer was
    kegged or bottled without also loading every reading a hydrometer sent
    during fermentation.
    """
    # Verify batch exists
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    query = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.batch_id == batch_id
    )
    if source is not None:
        query = query.filter(models.FermentationReadings.source == source)
    if since is not None:
        query = query.filter(models.FermentationReadings.timestamp >= as_utc(since))

    # Readings ordered by timestamp
    return query.order_by(models.FermentationReadings.timestamp).all()


@router.put(
    "/fermentation/readings/{reading_id}",
    response_model=schemas.FermentationReading,
    tags=["fermentation"],
    summary="Update fermentation reading",
    response_description="The updated fermentation reading",
)
def update_fermentation_reading(
    reading_id: int,
    reading: schemas.FermentationReadingUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an existing fermentation reading.

    Allows modifying any field of a previously recorded reading.
    """
    db_reading = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.id == reading_id)
        .first()
    )

    if not db_reading:
        raise HTTPException(status_code=404, detail="Fermentation reading not found")

    # Update fields. One that was saved empty before can still be hidden.
    said_something = _says_something(db_reading)
    raw = db_reading.raw
    with _saving_reading(db, db_reading.batch):
        if (
            db_reading.source == SOURCE_DEVICE
            and isinstance(raw, dict)
            and reading.model_dump(exclude_unset=True).get("gravity", db_reading.gravity) != db_reading.gravity
        ):
            # The brewer's figure now, no longer the calibration's: recalculating
            # the stored readings leaves it alone (``devices._corrected_by_hand``).
            db_reading.raw = {key: value for key, value in raw.items() if key != "calibrated"}
        for key, value in reading.model_dump(exclude_unset=True).items():
            setattr(db_reading, key, value)
        if said_something and not _says_something(db_reading):
            db.rollback()
            _refuse_empty()
    db.refresh(db_reading)

    return db_reading


@router.delete(
    "/fermentation/readings/{reading_id}",
    status_code=204,
    tags=["fermentation"],
    summary="Delete fermentation reading",
    response_description="No content on successful deletion.",
)
def delete_fermentation_reading(reading_id: int, db: Session = Depends(get_db)):
    """
    Delete a fermentation reading.

    Permanently removes the reading from the database. Answers 204 with no
    body (#233).
    """
    db_reading = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.id == reading_id)
        .first()
    )

    if not db_reading:
        raise HTTPException(status_code=404, detail="Fermentation reading not found")

    with following_rows(db, db_reading.batch):
        db.delete(db_reading)
    db.commit()


def _gravity_unit(device) -> Optional[str]:
    """The unit the device is set to send its gravity in, today."""
    config = device.configuration if device is not None else None
    return config.get("gravity_unit") if isinstance(config, dict) else None


@router.get(
    "/batches/{batch_id}/fermentation/chart-data",
    response_model=schemas.FermentationChartData,
    tags=["fermentation"],
    summary="Get formatted chart data for fermentation readings",
    response_description="Formatted data ready for charting libraries",
)
def get_fermentation_chart_data(batch_id: int, db: Session = Depends(get_db)):
    """
    Get fermentation readings formatted for charting.

    Returns parallel arrays of timestamps, gravity, temperature, pH,
    and calculated metrics (ABV, attenuation) suitable for use with
    Chart.js, D3.js, or other visualization libraries.

    ``device_id`` runs parallel to the other arrays (``None`` for a reading a
    human entered) and ``devices`` names every device that appears, so a batch
    split across fermenters -- one sensor each -- can be drawn as one series
    per fermenter instead of a single line zigzagging between them. Device
    readings taken lying flat keep their temperature but have gravity, ABV and
    attenuation set to ``None``; their ids are listed in ``flat_reading_id`` so
    the page can say why. That is a real measurement: dropping the whole row
    leaves the chart empty for a batch whose first evening was all taken flat.

    A gravity or temperature that cannot be right is ``None`` too and listed in
    ``impossible_gravity`` / ``impossible_temperature`` with what was sent
    (#312), and a reading dated in the future is left out until then and listed
    in ``future_reading_id`` (#313). ``modules/readings_that_count`` decides
    all three.

    Readings the brewer excluded (``0075``, e.g. taken while the iSpindel was
    being handled) are left out of every array -- so out of the chart and the
    stat cards built from it -- and listed in ``excluded_reading_id`` instead.
    The readings list endpoint still returns them, flagged.

    A cider that was back-sweetened (a ``back_sweeten`` step record): the
    sweetener raised the gravity, so from the moment it went in a reading's
    ABV is the alcohol made before it, thinned by the litres added, plus
    whatever has fermented since, and its attenuation stays that of the must
    (``modules/must.py::BackSweetening``). Readings before it are as they were.
    """
    # Verify batch exists and get original gravity
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()

    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    # The OG the ABV and attenuation run from: the one measured on brew day,
    # and the recipe's only when none was recorded. The recipe's alone put a
    # beer that came in 8 points high on the chart as weaker than it is.
    recipe = batch.recipe
    original_gravity = batch.measured_og or ((recipe.og or recipe.est_og) if recipe else None)

    # Get readings ordered by timestamp
    readings = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.batch_id == batch_id)
        .order_by(models.FermentationReadings.timestamp)
        .all()
    )

    sweetening = must.back_sweetening_for_batch(batch)
    # Not in the OG, but it ferments too (#453).
    added = after_the_boil(batch).gravity

    # Build parallel arrays for charting
    timestamps = []
    gravity = []
    temperature = []
    ph = []
    pressure_bar = []
    abv = []
    attenuation = []
    device_ids = []
    removed_devices = []
    reading_ids = []
    flat_reading_ids = []
    excluded_reading_ids = []
    future_reading_ids = []
    impossible = {"gravity": [], "temperature": []}
    plato_device_ids = []
    sent_by: dict[int, list] = {}
    devices: dict[str, str] = {}

    for reading in readings:
        if reading.excluded:
            excluded_reading_ids.append(reading.id)
            continue
        if counts.in_future(reading.timestamp):
            future_reading_ids.append(reading.id)
            continue
        timestamps.append(reading.timestamp.isoformat())
        device_ids.append(reading.device_id)
        removed_devices.append(counts.removed_device(reading))
        reading_ids.append(reading.id)
        if reading.device_id is not None and str(reading.device_id) not in devices:
            device = reading.device
            devices[str(reading.device_id)] = (
                device.name
                if device is not None and device.name
                else f"Device {reading.device_id}"
            )
        temperature.append(counts.possible_temperature(reading.temperature))
        ph.append(reading.ph)
        pressure_bar.append(reading.pressure_bar)

        flat = counts.is_flat(reading.raw)
        if flat:
            flat_reading_ids.append(reading.id)
        for value in counts.impossible_values(reading.gravity, reading.temperature):
            if value == "gravity" and flat:
                continue  # said already: it was not floating
            impossible[value].append(
                schemas.ImpossibleValue(reading_id=reading.id, value=getattr(reading, value))
            )
        if reading.device_id is not None and not (reading.raw or {}).get("calibrated"):
            sent_by.setdefault(reading.device_id, []).append(reading)
        if (
            not flat
            and reading.device_id not in (None, *plato_device_ids)
            and counts.looks_like_plato(reading, _gravity_unit(reading.device))
        ):
            plato_device_ids.append(reading.device_id)

        usable = counts.usable_gravity(reading)
        gravity.append(usable)
        # Without a gravity there is nothing to work out: a reading of the pH
        # alone is no 0 % ABV.
        if usable is None:
            abv.append(None)
            attenuation.append(None)
            continue

        if sweetening is not None and sweetening.applies_to(reading.timestamp):
            sweetened_abv = sweetening.abv(original_gravity, reading.gravity)
            sweetened_attenuation = sweetening.attenuation(original_gravity)
            if sweetened_abv is not None and sweetened_attenuation is not None:
                abv.append(round(sweetened_abv, 2))
                attenuation.append(round(sweetened_attenuation, 1))
                continue

        # Calculate ABV and attenuation if we have both OG and current gravity
        if original_gravity:
            try:
                calculated_attenuation = calculate_attenuation(
                    original_gravity, reading.gravity
                )
                calculated_abv = calculate_abv(original_gravity + added, reading.gravity)
                abv.append(round(calculated_abv, 2))
                attenuation.append(round(calculated_attenuation, 1))
            except ValueError:
                # If gravity hasn't dropped yet or invalid values
                abv.append(0.0)
                attenuation.append(0.0)
        else:
            # A temperature or a pH alone, or no OG: not known, which is not 0 %.
            abv.append(None)
            attenuation.append(None)

    sg_device_ids, other_unit_device_ids = [], []
    for device_id, rows in sent_by.items():
        in_plato = counts.sent_in_plato(rows)
        if in_plato is None:
            continue
        now = is_plato_unit(_gravity_unit(rows[0].device))
        # One corrected by hand is right, whatever its unit was.
        stored = {
            is_plato_unit(row.raw.get("gravity_unit"))
            for row in rows
            if row.raw
            and row.raw.get("gravity_received") is not None
            and row.gravity == sg_from(row.raw["gravity_received"], row.raw.get("gravity_unit"))
        }
        if now and not in_plato and True in stored:
            sg_device_ids.append(device_id)
        elif now == in_plato and (not now) in stored:
            other_unit_device_ids.append(device_id)

    return schemas.FermentationChartData(
        timestamps=timestamps,
        gravity=gravity,
        temperature=temperature,
        ph=ph,
        abv=abv,
        attenuation=attenuation,
        device_id=device_ids,
        removed_device=removed_devices,
        reading_id=reading_ids,
        flat_reading_id=flat_reading_ids,
        pressure_bar=pressure_bar,
        devices=devices,
        excluded_reading_id=excluded_reading_ids,
        future_reading_id=future_reading_ids,
        impossible_gravity=impossible["gravity"],
        impossible_temperature=impossible["temperature"],
        plato_device_id=plato_device_ids,
        sg_device_id=sg_device_ids,
        other_unit_device_id=other_unit_device_ids,
    )


# --- bulk actions on a batch's readings (0075) ------------------------------
#
# The iSpindel reports every 15 minutes whatever is happening to it: lifted out
# to check, moved between fermenters, shaken while dry hopping. Fixing that one
# reading at a time is a chore the brewer used to do by deleting rows. These two
# routes act on many at once -- by id (rows ticked in the readings table) or by
# time window and fermenter ("A was in my hand from 10:05 to 10:40").


def _select_readings(db: Session, batch_id: int, selection: schemas.ReadingSelection):
    """The batch's readings a bulk request names. 404/422 on a bad request."""
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    query = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.batch_id == batch_id
    )
    if selection.reading_ids is not None:
        if not selection.reading_ids:
            raise HTTPException(status_code=422, detail="No readings selected")
        ids = set(selection.reading_ids)
        rows = query.filter(models.FermentationReadings.id.in_(ids)).all()
        # Every id must be this batch's: never act on part of a selection, and
        # never on another batch's reading.
        if len(rows) != len(ids):
            raise HTTPException(
                status_code=422,
                detail="Some of those readings do not belong to this batch",
            )
        return rows

    if selection.start is None or selection.end is None:
        raise HTTPException(
            status_code=422,
            detail="Select readings by id, or give both start and end of a time window",
        )
    # A bound without a zone is UTC, as in the readings list; compared as they
    # came, one with a zone and one without were a 500 (#173).
    start, end = as_utc(selection.start), as_utc(selection.end)
    if end < start:
        raise HTTPException(status_code=422, detail="The window ends before it starts")
    if selection.device_id is not None and selection.manual_only:
        raise HTTPException(
            status_code=422,
            detail="Choose a fermenter or readings without one, not both",
        )
    query = query.filter(
        models.FermentationReadings.timestamp >= start,
        models.FermentationReadings.timestamp <= end,
    )
    if selection.device_id is not None:
        query = query.filter(models.FermentationReadings.device_id == selection.device_id)
    elif selection.manual_only:
        query = query.filter(models.FermentationReadings.device_id.is_(None))
    rows = query.order_by(models.FermentationReadings.timestamp).all()
    if selection.manual_only:
        # Not those of a device that was deleted (#336).
        return [row for row in rows if counts.removed_device(row) is None]
    return rows


@router.post(
    "/batches/{batch_id}/fermentation/readings/exclude",
    response_model=schemas.ReadingBulkResult,
    tags=["fermentation"],
    summary="Hide readings from the chart, or put them back",
)
def exclude_fermentation_readings(
    batch_id: int,
    request: schemas.ReadingExcludeRequest,
    db: Session = Depends(get_db),
):
    """Set ``excluded`` on the selected readings. Reversible; nothing is deleted.

    Returns only the readings whose flag actually changed, so a repeat of the
    same request reports zero.
    """
    rows = _select_readings(db, batch_id, request)
    changed = [row for row in rows if bool(row.excluded) != request.excluded]
    with following_rows(db, db.get(models.Batches, batch_id)):
        for row in changed:
            row.excluded = request.excluded
    # Hiding a stretch leaves a window note per fermenter on the timeline
    # (0076), so the gap in the curve explains itself; with ``note_title`` the
    # note is the brewer's own. Putting readings back writes nothing, and nor
    # does the readings table's one-row eye button (one reading, no title): a
    # note per stray spike would bury the ones that matter.
    notes = []
    wants_note = (
        request.reading_ids is None or len(changed) > 1 or bool(request.note_title)
    )
    typed = bool(request.note_title or request.note_body)
    if request.excluded and (typed or (changed and wants_note)):
        window = (
            (request.start, request.end) if request.reading_ids is None else None
        )
        notes = batch_annotations.add_exclude_notes(
            db,
            batch_id,
            # What the brewer typed is kept, also over readings hidden before.
            (changed or rows) if typed else changed,
            window=window,
            title=request.note_title.strip() if request.note_title else None,
            body=request.note_body,
            kind=request.note_kind,
            device_id=request.device_id,
        )
    db.commit()
    return schemas.ReadingBulkResult(
        count=len(changed),
        reading_ids=[row.id for row in changed],
        annotation_ids=[note.id for note in notes],
    )


@router.post(
    "/batches/{batch_id}/fermentation/readings/delete",
    response_model=schemas.ReadingBulkResult,
    tags=["fermentation"],
    summary="Delete several readings at once",
)
def delete_fermentation_readings(
    batch_id: int,
    selection: schemas.ReadingSelection,
    db: Session = Depends(get_db),
):
    """Permanently delete the selected readings. The page asks before calling."""
    rows = _select_readings(db, batch_id, selection)
    ids = [row.id for row in rows]
    with following_rows(db, db.get(models.Batches, batch_id)):
        for row in rows:
            db.delete(row)
    db.commit()
    return schemas.ReadingBulkResult(count=len(ids), reading_ids=ids)
