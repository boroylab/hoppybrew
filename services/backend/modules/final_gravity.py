"""The brewer's word that a final gravity is right for this beer.

A beer that stops well above the FG that was expected may be stuck, and every
warning about that comes back until somebody says otherwise
(``modules/packaging_checks``). A high FG can be right: after a warm mash, with
a yeast that leaves a lot, in a beer without alcohol. Then the brewer says so
once, and the gravity they named is what the beer is measured against.

Kept as one of HoppyBrew's own notes on the batch's timeline
(``batch_annotations``), keyed by the gravity: it can be seen where the readings
are, and deleting it there takes the word back.

Not for a cider: all of its sugar ferments, so only a stopped yeast makes a high
gravity right, and that is the Stabilise step.
"""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.batch_annotations import KIND_AUTO, SOURCE_SYSTEM
from Database.timestamps import utc_now
from modules import beverage_types

KEY_PREFIX = "fg-is-right:"


def can_be_said(batch) -> bool:
    return beverage_types.is_wort_based(batch.beverage_type)


def _notes(db: Session, batch) -> List["models.BatchAnnotation"]:
    return (
        db.query(models.BatchAnnotation)
        .filter(
            models.BatchAnnotation.batch_id == batch.id,
            models.BatchAnnotation.system_key.like(KEY_PREFIX + "%"),
        )
        .all()
    )


def said(db: Session, batch) -> Optional[float]:
    """The gravity the brewer called right, or None."""
    if not can_be_said(batch):
        return None
    for note in _notes(db, batch):
        if not note.dismissed:
            return float(note.system_key[len(KEY_PREFIX):])
    return None


def say(db: Session, batch, gravity: float) -> None:
    """``gravity`` is right for this beer; an earlier word is replaced. No commit."""
    key = f"{KEY_PREFIX}{gravity:.3f}"
    found = None
    for note in _notes(db, batch):
        if note.system_key == key:
            found = note
        else:
            note.dismissed = True
    if found is None:
        found = models.BatchAnnotation(
            batch_id=batch.id,
            kind=KIND_AUTO,
            source=SOURCE_SYSTEM,
            system_key=key,
            title=f"{gravity:.3f} is the right final gravity",
        )
        db.add(found)
    found.dismissed = False
    found.starts_at = utc_now()


def take_back(db: Session, batch) -> None:
    """The forecast counts again. No commit."""
    for note in _notes(db, batch):
        note.dismissed = True
