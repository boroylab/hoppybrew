"""What the product search reads in each name, and "not the same" (#317).

Two columns on ``supplier_products``: ``search_reading`` (JSON, what
``modules/product_words.py`` reads in the name) and ``stands_apart`` (the
brewer said the product is not the same as the others; false for every row
there is).

**Data step**: every product is read once here, so the first search is as
quick as the next. The tags for a disconnect's side are added too, in the
languages they were not read in before. If the module cannot be imported (a
later release moved it), the step is skipped: the search reads such a row
itself.

Safe to re-run. The downgrade drops the columns; the readings can be computed
again, the brewer's "not the same" cannot, and their number is logged first.

Revision ID: 0126_product_search
Revises: 0125_priming_pressure
Create Date: 2026-12-26
"""

import json
import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0126_product_search"
down_revision = "0125_priming_pressure"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "supplier_products"
TAGS = "supplier_product_tags"
BATCH = 500


def _columns() -> set:
    insp = sa.inspect(op.get_bind())
    return {column["name"] for column in insp.get_columns(TABLE)} if insp.has_table(TABLE) else set()


def upgrade() -> None:
    present = _columns()
    if not present:
        return
    if "search_reading" not in present:
        op.add_column(TABLE, sa.Column("search_reading", sa.JSON(), nullable=True))
    if "stands_apart" not in present:
        op.add_column(TABLE, sa.Column(
            "stands_apart", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    _read_names(op.get_bind())


def _read_names(bind) -> None:
    try:
        from modules.product_taxonomy import CLASSIFIER_VERSION
        from modules.product_words import read_listing, side_tags
    except Exception as exc:  # pragma: no cover - a later release moved it
        log.warning("0126: the word table is not importable (%s); names are read when searched", exc)
        return
    rows = bind.execute(sa.text(
        f"SELECT id, name, manufacturer, external_product_id, product_url, product_data, taxonomy_subcategory "
        f"FROM {TABLE} WHERE taxonomy_subcategory IS NOT NULL ORDER BY id"
    )).fetchall()
    update = sa.text(
        f"UPDATE {TABLE} SET search_reading = :reading, taxonomy_version = :version WHERE id = :id"
    ).bindparams(sa.bindparam("reading", type_=sa.JSON()))
    tagged = {tuple(row) for row in bind.execute(
        sa.text(f"SELECT product_id, tag FROM {TAGS} WHERE tag IN ('liquid-side', 'gas-side')"))}
    updates, tags = [], []
    for row in rows:
        data = row.product_data
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                data = None
        reading = read_listing(
            row.name, row.taxonomy_subcategory, manufacturer=row.manufacturer,
            shop_number=row.external_product_id, url=row.product_url, data=data,
        )
        updates.append({"id": row.id, "reading": reading.as_json(), "version": CLASSIFIER_VERSION})
        tags.extend({"id": row.id, "tag": tag} for tag in side_tags(reading) if (row.id, tag) not in tagged)
    for start in range(0, len(updates), BATCH):
        bind.execute(update, updates[start:start + BATCH])
    for start in range(0, len(tags), BATCH):
        bind.execute(sa.text(f"INSERT INTO {TAGS} (product_id, tag) VALUES (:id, :tag)"), tags[start:start + BATCH])
    log.info("0126: read %d product name(s), added %d tag(s)", len(updates), len(tags))


def downgrade() -> None:
    present = _columns()
    if "stands_apart" in present:
        said = op.get_bind().execute(sa.text(f"SELECT count(*) FROM {TABLE} WHERE stands_apart")).scalar()
        if said:
            log.warning("0126 downgrade: %d product(s) lose the brewer's \"not the same\"", said)
    names = [name for name in ("search_reading", "stands_apart") if name in present]
    if names:
        with op.batch_alter_table(TABLE) as batch:
            for name in names:
                batch.drop_column(name)
