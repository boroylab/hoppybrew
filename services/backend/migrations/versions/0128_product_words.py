"""The names of the shops' products, read again by the corrected words.

The stored reading of a name is what the product search looks through. The
words were corrected (unmalted grain, hops with the name of another in theirs,
the number and the pack of a yeast, the side of a disconnect), and a reading of
older words is not used: each search would read every name itself, which takes
seconds with thousands of products, until the shop's prices are read again.

**Data step**: only a reading that is not of the current words is made again,
with the tag for a disconnect's side that comes from it. Prices, packs, the
place in our tree and what the brewer said are not touched. If the module cannot
be imported (a later release moved it), the step is skipped and the search reads
such a row itself.

Safe to re-run. The downgrade has nothing to take back: the older words read a
name again too.

Revision ID: 0128_product_words
Revises: 0127_mash_step_position
Create Date: 2026-12-27
"""

import json
import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0128_product_words"
down_revision = "0127_mash_step_position"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "supplier_products"
TAGS = "supplier_product_tags"
BATCH = 500


def _loaded(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(TABLE) or "search_reading" not in {c["name"] for c in insp.get_columns(TABLE)}:
        return
    try:
        from modules.product_taxonomy import CLASSIFIER_VERSION, extract_tags
        from modules.product_words import Reading, read_listing, side_tags
    except Exception as exc:  # pragma: no cover - a later release moved it
        log.warning("0128: the word table is not importable (%s); names are read when searched", exc)
        return
    rows = bind.execute(sa.text(
        f"SELECT id, name, manufacturer, external_product_id, product_url, product_data, taxonomy_subcategory, "
        f"search_reading FROM {TABLE} WHERE taxonomy_subcategory IS NOT NULL "
        f"AND (taxonomy_version IS NULL OR taxonomy_version <> :version) ORDER BY id"
    ), {"version": CLASSIFIER_VERSION}).fetchall()
    tagged = {tuple(row) for row in bind.execute(
        sa.text(f"SELECT product_id, tag FROM {TAGS} WHERE tag IN ('liquid-side', 'gas-side')"))}
    updates, added, removed = [], [], []
    for row in rows:
        data = _loaded(row.product_data)
        reading = read_listing(
            row.name, row.taxonomy_subcategory, manufacturer=row.manufacturer,
            shop_number=row.external_product_id, url=row.product_url, data=data,
        )
        path = data.get("shop_category_path") if isinstance(data, dict) else None
        updates.append({"id": row.id, "reading": reading.as_json(), "version": CLASSIFIER_VERSION})
        before = side_tags(Reading.from_json(_loaded(row.search_reading) or {}))
        now = side_tags(reading)
        added.extend({"id": row.id, "tag": tag} for tag in now if (row.id, tag) not in tagged)
        removed.extend({"id": row.id, "tag": tag} for tag in before
                       if tag not in now and (row.id, tag) in tagged and tag not in extract_tags(row.name, path and str(path)))
    update = sa.text(
        f"UPDATE {TABLE} SET search_reading = :reading, taxonomy_version = :version WHERE id = :id"
    ).bindparams(sa.bindparam("reading", type_=sa.JSON()))
    for statement, values in (
        (update, updates),
        (sa.text(f"INSERT INTO {TAGS} (product_id, tag) VALUES (:id, :tag)"), added),
        (sa.text(f"DELETE FROM {TAGS} WHERE product_id = :id AND tag = :tag"), removed),
    ):
        for start in range(0, len(values), BATCH):
            bind.execute(statement, values[start:start + BATCH])
    log.info("0128: read %d product name(s) again, tags: %d added, %d removed", len(updates), len(added), len(removed))


def downgrade() -> None:
    """Nothing to take back: the older words read a name of another version again."""
