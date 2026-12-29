# api/endpoints/references.py

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
from utils.upload_limits import read_upload_capped, xml_limit
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.pagination import PaginationParams, paginate
import xml.etree.ElementTree as ET
from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring as safe_fromstring
from fastapi.responses import StreamingResponse
import io
from pydantic import BaseModel, ConfigDict

router = APIRouter()

# ``references.url`` is UNIQUE. Saving a URL that is already there is an
# ordinary mistake, so it is answered as a conflict the page can show rather
# than the bare 500 an unhandled IntegrityError becomes (#370).
DUPLICATE_URL_DETAIL = "A reference with this URL already exists."

# References Endpoints


def _element_text(element, tag, default=None):
    child = element.find(tag)
    if child is None or child.text is None:
        return default
    return child.text


class ReferenceImportResponse(BaseModel):
    message: str
    imported_records: int
    skipped_records: int

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "References imported successfully",
                "imported_records": 12,
                "skipped_records": 2,
            }
        }
    )


@router.post(
    "/references/import",
    response_model=ReferenceImportResponse,
    summary="Import references from BeerXML",
    response_description="Outcome of the import operation summarising processed records.",
)
async def import_references(
    db: Session = Depends(get_db), file: UploadFile = File(...)
):
    # In chunks: past MAX_XML_UPLOAD_SIZE it is a 413 before the rest is read.
    contents = await read_upload_capped(file, xml_limit())
    # Parsing and DB writes run in a threadpool, so this async handler never
    # blocks the event loop (#230).
    return await run_in_threadpool(_import_references_sync, contents, db)


def _import_references_sync(contents, db: Session) -> ReferenceImportResponse:
    try:
        # defusedxml: the file is the user's, so no entity expansion
        # ("billion laughs") and no external entities or DTDs.
        tree = ET.ElementTree(safe_fromstring(contents))
    except (ET.ParseError, DefusedXmlException) as parse_error:
        raise HTTPException(
            status_code=400,
            detail=f"Provided file is not valid XML: {parse_error}",
        ) from parse_error
    root = tree.getroot()
    imported_count = 0
    skipped_count = 0
    # URLs already stored, plus the ones this file has added so far: the column
    # is UNIQUE, so one repeated URL used to fail the whole import at commit
    # with a 500 (#370). A repeat is skipped and counted, like a malformed one.
    seen_urls = {url for (url,) in db.query(models.References.url).all()}
    for ref_element in root.findall("reference"):
        name = _element_text(ref_element, "name")
        url = _element_text(ref_element, "url")
        if not name or not url:
            # Skip malformed records rather than failing the whole import
            skipped_count += 1
            continue
        if url in seen_urls:
            skipped_count += 1
            continue
        seen_urls.add(url)
        description = _element_text(ref_element, "description", "")
        category = _element_text(ref_element, "category", "")
        reference = models.References(
            name=name,
            url=url,
            description=description,
            category=category,
            favicon_url=_element_text(ref_element, "favicon_url"),
        )
        db.add(reference)
        imported_count += 1
    try:
        db.commit()
    except Exception as exc:
        raise_for_db_write(exc, db, conflict_detail=DUPLICATE_URL_DETAIL)
    return ReferenceImportResponse(
        message="References imported successfully",
        imported_records=imported_count,
        skipped_records=skipped_count,
    )


@router.get("/references/export")
def export_references(db: Session = Depends(get_db)):
    references = db.query(models.References).all()
    root = ET.Element("references")
    for reference in references:
        ref_element = ET.SubElement(root, "reference")
        ET.SubElement(ref_element, "id").text = str(reference.id)
        ET.SubElement(ref_element, "name").text = reference.name
        ET.SubElement(ref_element, "url").text = reference.url
        ET.SubElement(
            ref_element, "description").text = reference.description or ""
        ET.SubElement(ref_element, "category").text = reference.category or ""
        ET.SubElement(
            ref_element, "favicon_url").text = reference.favicon_url or ""
        ET.SubElement(
            ref_element, "created_at").text = reference.created_at.isoformat()
        ET.SubElement(ref_element, "updated_at").text = (
            reference.updated_at.isoformat() if reference.updated_at else ""
        )
    tree = ET.ElementTree(root)
    xml_io = io.BytesIO()
    tree.write(xml_io, encoding="utf-8", xml_declaration=True)
    xml_io.seek(0)
    return StreamingResponse(
        xml_io,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=references.xml"},
    )


@router.get("/references", response_model=List[schemas.Reference])
def get_all_references(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Return all references.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all references (unchanged legacy behaviour).
    """
    return paginate(db.query(models.References), response, pagination)


@router.get("/references/{reference_id}", response_model=schemas.Reference)
def get_reference(reference_id: int, db: Session = Depends(get_db)):
    reference = (
        db.query(models.References).filter(
            models.References.id == reference_id).first()
    )
    if not reference:
        raise HTTPException(status_code=404, detail="Reference not found")
    return reference


@router.post("/references", response_model=schemas.Reference, status_code=201)
def create_reference(
    reference: schemas.ReferenceCreate, db: Session = Depends(get_db)
):
    # The site itself is not asked for its icon: no page shows one (#372), and
    # a slow site, or no internet, held the save up for many seconds.
    db_reference = models.References(**reference.model_dump())
    db.add(db_reference)
    try:
        db.commit()
    except Exception as exc:
        raise_for_db_write(exc, db, conflict_detail=DUPLICATE_URL_DETAIL)
    db.refresh(db_reference)
    return db_reference


@router.delete("/references/{reference_id}", status_code=204)
def delete_reference(reference_id: int, db: Session = Depends(get_db)):
    """Delete a reference. Answers 204 with no body (#233)."""
    reference = (
        db.query(models.References).filter(
            models.References.id == reference_id).first()
    )
    if not reference:
        raise HTTPException(status_code=404, detail="Reference not found")
    db.delete(reference)
    db.commit()


@router.put("/references/{reference_id}", response_model=schemas.Reference)
def update_reference(
    reference_id: int,
    reference: schemas.ReferenceUpdate,
    db: Session = Depends(get_db),
):
    db_reference = (
        db.query(models.References).filter(
            models.References.id == reference_id).first()
    )
    if not db_reference:
        raise HTTPException(status_code=404, detail="Reference not found")
    for key, value in reference.model_dump().items():
        setattr(db_reference, key, value)
    try:
        db.commit()
    except Exception as exc:
        raise_for_db_write(exc, db, conflict_detail=DUPLICATE_URL_DETAIL)
    db.refresh(db_reference)
    return db_reference
