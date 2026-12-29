"""Storing our category tree and tags on supplier products (#711).

``modules/product_taxonomy.py`` decides (pure functions), and
``modules/catalogue/category.py`` when a name says plainly that its shop put it
in the wrong section; this module puts the result on ``supplier_products``
(``taxonomy_*`` columns, and what the search and the catalogue read in the
name, #317, #416) and ``supplier_product_tags``.

Every writer of a supplier product calls ``apply_taxonomy`` after setting
the name, the coarse category and ``product_data`` (the catalogue scraper on
every upsert, the older scrapers, the CSV import). ``reclassify`` brings
rows classified by older rules up to date (``tools/reclassify_products.py``).

No FastAPI here; the session is passed in.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Set, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from modules.catalogue.category import corrected
from modules.catalogue.offers import offer_facts
from modules.product_taxonomy import CLASSIFIER_VERSION, SUBCATEGORY_PARENT, classify
from modules.product_words import read_listing, side_tags


def shop_category_path(row) -> Optional[str]:
    data = row.product_data
    if isinstance(data, dict):
        path = data.get("shop_category_path")
        return str(path) if path else None
    return None


def read_row(row: Any) -> Tuple[Dict[str, Any], Set[str]]:
    """What our rules make of one listing: the values of its columns, and its
    tags. ``row`` is a model, or a row of the table with the same names."""
    result = classify(row.name, shop_category_path(row), row.category)
    category, subcategory, source = result.category, result.subcategory, result.source

    def read():
        return read_listing(
            row.name, subcategory, manufacturer=row.manufacturer,
            shop_number=row.external_product_id, url=row.product_url, data=row.product_data,
        )

    reading = read()
    better = corrected(row.name, subcategory, reading)
    if better:
        category, subcategory, source = SUBCATEGORY_PARENT[better], better, "name"
        reading = read()
    return {
        "taxonomy_category": category,
        "taxonomy_subcategory": subcategory,
        "taxonomy_source": source,
        "taxonomy_version": CLASSIFIER_VERSION,
        "search_reading": reading.as_json(),
        "offer_facts": offer_facts(row, subcategory, reading),
    }, {*result.tags, *side_tags(reading)}


def apply_taxonomy(row) -> bool:
    """Classify one product and store the result on it. Returns whether
    anything changed. The caller commits."""
    values, wanted = read_row(row)
    changed = False
    for attr, value in values.items():
        if getattr(row, attr) != value:
            setattr(row, attr, value)
            changed = True
    current = {tag_row.tag: tag_row for tag_row in row.tag_rows}
    for tag, tag_row in current.items():
        if tag not in wanted:
            row.tag_rows.remove(tag_row)
            changed = True
    for tag in sorted(wanted - set(current)):
        row.tag_rows.append(supplier_models.SupplierProductTag(tag=tag))
        changed = True
    return changed


def reclassify(db: Session, *, everything: bool = False, batch_size: int = 200) -> Dict[str, int]:
    """Classify the products not classified by the current rules (or all of
    them), committing in batches. Returns ``{"seen": n, "changed": m}``."""
    model = supplier_models.SupplierProduct
    query = db.query(model.id)
    if not everything:
        query = query.filter(or_(
            model.taxonomy_version.is_(None),
            model.taxonomy_version != CLASSIFIER_VERSION,
        ))
    ids = [row_id for (row_id,) in query.order_by(model.id).all()]
    seen = changed = 0
    for start in range(0, len(ids), batch_size):
        chunk = ids[start:start + batch_size]
        for row in db.query(model).filter(model.id.in_(chunk)).all():
            seen += 1
            if apply_taxonomy(row):
                changed += 1
        db.commit()
    if changed:
        from modules.catalogue.service import regroup

        regroup(db)
        db.commit()
    return {"seen": seen, "changed": changed}
