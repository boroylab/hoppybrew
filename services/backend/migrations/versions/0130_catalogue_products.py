"""One product for the listings of several shops (#416).

``catalogue_products`` is a product whatever each shop calls it, and
``supplier_products.catalogue_product_id`` says which one a listing is.
``offer_facts`` keeps what a listing states about its pack, form, harvest,
best-before date and maker, so thousands of prices can be compared without
reading the names again.

**Data step**: every listing is read again by the current rules (its place in
our tree, its tags, its facts), then they are put together. Names, prices,
stock, links and what the brewer said ("not the same") are not touched. If the
modules cannot be imported (a later release moved them) the step is skipped;
the next price update does it.

The downgrade drops the table and the two columns. Everything in them is
worked out from the listings. Safe to re-run.

Revision ID: 0130_catalogue_products
Revises: 0129_gone_shop_names
Create Date: 2026-12-27
"""

import json
import logging
from types import SimpleNamespace

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0130_catalogue_products"
down_revision = "0129_gone_shop_names"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "supplier_products"
TAGS = "supplier_product_tags"
PRODUCTS = "catalogue_products"
FOREIGN_KEY = "fk_supplier_products_catalogue_product_id"
INDEX = "ix_supplier_products_catalogue_product_id"
BATCH = 500
READ = (
    "id, name, manufacturer, category, price, package_size, package_unit, package_size_value, harvest_year, "
    "external_product_id, product_url, product_data"
)


def _loaded(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _add_schema(bind) -> None:
    insp = sa.inspect(bind)
    if not insp.has_table(PRODUCTS):
        op.create_table(
            PRODUCTS,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(200), nullable=True, unique=True),
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("maker", sa.String(255), nullable=True),
            sa.Column("level", sa.String(10), nullable=False),
            sa.Column("taxonomy_category", sa.String(40), nullable=True),
            sa.Column("taxonomy_subcategory", sa.String(40), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    present = {column["name"] for column in insp.get_columns(TABLE)}
    with op.batch_alter_table(TABLE) as batch:
        if "offer_facts" not in present:
            batch.add_column(sa.Column("offer_facts", sa.JSON(), nullable=True))
        if "catalogue_product_id" not in present:
            batch.add_column(sa.Column("catalogue_product_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(FOREIGN_KEY, PRODUCTS, ["catalogue_product_id"], ["id"], ondelete="SET NULL")
    if INDEX not in {index["name"] for index in sa.inspect(bind).get_indexes(TABLE)}:
        op.create_index(INDEX, TABLE, ["catalogue_product_id"])


def _read_again(bind) -> None:
    try:
        from sqlalchemy.orm import Session

        from modules.catalogue.service import regroup
        from modules.product_taxonomy_service import read_row
    except Exception as exc:  # pragma: no cover - a later release moved it
        log.warning("0130: the rules are not importable (%s); the next price update reads the products", exc)
        return
    rows = bind.execute(sa.text(f"SELECT {READ} FROM {TABLE} ORDER BY id")).fetchall()
    if not rows:
        return
    tagged = {}
    for product_id, tag in bind.execute(sa.text(f"SELECT product_id, tag FROM {TAGS}")):
        tagged.setdefault(product_id, set()).add(tag)
    updates, added, removed = [], [], []
    for row in rows:
        listing = SimpleNamespace(**{**row._mapping, "product_data": _loaded(row.product_data)})
        values, tags = read_row(listing)
        updates.append({"id": row.id, **values})
        now = tagged.get(row.id, set())
        added.extend({"id": row.id, "tag": tag} for tag in tags - now)
        removed.extend({"id": row.id, "tag": tag} for tag in now - tags)
    update = sa.text(
        f"UPDATE {TABLE} SET taxonomy_category = :taxonomy_category, taxonomy_subcategory = :taxonomy_subcategory, "
        "taxonomy_source = :taxonomy_source, taxonomy_version = :taxonomy_version, search_reading = :search_reading, "
        "offer_facts = :offer_facts WHERE id = :id"
    ).bindparams(sa.bindparam("search_reading", type_=sa.JSON()), sa.bindparam("offer_facts", type_=sa.JSON()))
    for statement, values in (
        (update, updates),
        (sa.text(f"INSERT INTO {TAGS} (product_id, tag) VALUES (:id, :tag)"), added),
        (sa.text(f"DELETE FROM {TAGS} WHERE product_id = :id AND tag = :tag"), removed),
    ):
        for start in range(0, len(values), BATCH):
            bind.execute(statement, values[start:start + BATCH])
    session = Session(bind=bind)
    log.info("0130: read %d listing(s) again; %s", len(rows), regroup(session))
    session.flush()


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    _add_schema(bind)
    _read_again(bind)


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table(TABLE):
        present = {column["name"] for column in insp.get_columns(TABLE)}
        if INDEX in {index["name"] for index in insp.get_indexes(TABLE)}:
            op.drop_index(INDEX, table_name=TABLE)
        with op.batch_alter_table(TABLE) as batch:
            if "catalogue_product_id" in present:
                batch.drop_constraint(FOREIGN_KEY, type_="foreignkey")
                batch.drop_column("catalogue_product_id")
            if "offer_facts" in present:
                batch.drop_column("offer_facts")
    if insp.has_table(PRODUCTS):
        op.drop_table(PRODUCTS)
