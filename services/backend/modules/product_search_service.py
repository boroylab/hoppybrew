"""The product search over the stored catalogue (#317).

What each listing's name says, for ``product_search.py`` to search in, and the
brewer's "not the same".

No FastAPI here; the session is passed in.
"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from modules import supplier_product_service
from modules.catalogue.service import place, regroup
from modules.product_taxonomy import CLASSIFIER_VERSION
from modules.product_words import Reading, read_listing

_AT_ONCE = 500


def readings_of(db: Session, rows: List[Any]) -> Dict[int, Reading]:
    """What each name says; read here for a row stored by older rules."""
    readings = {
        row.id: Reading.from_json(row.search_reading) for row in rows
        if row.taxonomy_version == CLASSIFIER_VERSION and row.search_reading
    }
    SP = supplier_models.SupplierProduct
    old = [row.id for row in rows if row.id not in readings]
    for start in range(0, len(old), _AT_ONCE):
        for row in db.query(
            SP.id, SP.name, SP.taxonomy_subcategory, SP.manufacturer, SP.external_product_id, SP.product_url,
            SP.product_data,
        ).filter(SP.id.in_(old[start:start + _AT_ONCE])):
            readings[row.id] = read_listing(
                row.name, row.taxonomy_subcategory, manufacturer=row.manufacturer,
                shop_number=row.external_product_id, url=row.product_url, data=row.product_data,
            )
    return readings


def set_apart(db: Session, product_id: int, apart: bool) -> Dict[str, Any]:
    """"Not the same as the others", or the same again."""
    product = supplier_product_service.get_product(db, product_id)
    product.stands_apart = apart
    if apart:
        place(db, product)
    else:
        # Which others it is like is only known by looking at all of them.
        regroup(db)
    db.commit()
    return {"product_id": product.id, "apart": product.stands_apart}
