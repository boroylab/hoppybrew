"""The name and country of a deleted shop, on the lines of its orders (#344).

Deleting a shop clears ``wanted_items.ordered_from_supplier_id``, and with it
went the only place an order had the shop's name. ``gone_supplier_name`` and
``gone_supplier_country`` keep both; they are written when the shop is deleted
and are empty while it exists. Orders whose shop is gone already stay without:
its name is nowhere any more.

The downgrade drops the columns, and the names with them; their number is
logged first. Safe to re-run.

Revision ID: 0129_gone_shop_names
Revises: 0128_product_words
Create Date: 2026-12-27
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0129_gone_shop_names"
down_revision = "0128_product_words"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "wanted_items"
COLUMNS = {"gone_supplier_name": 255, "gone_supplier_country": 3}


def _columns() -> set:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(TABLE)}


def upgrade() -> None:
    present = _columns()
    for name, length in COLUMNS.items():
        if name not in present:
            op.add_column(TABLE, sa.Column(name, sa.String(length), nullable=True))


def downgrade() -> None:
    present = _columns()
    if "gone_supplier_name" in present:
        kept = op.get_bind().execute(
            sa.text("SELECT count(*) FROM wanted_items WHERE gone_supplier_name IS NOT NULL")
        ).scalar()
        if kept:
            log.warning("0129: %s order lines lose the name of their deleted shop", kept)
    with op.batch_alter_table(TABLE) as batch:
        for name in COLUMNS:
            if name in present:
                batch.drop_column(name)
