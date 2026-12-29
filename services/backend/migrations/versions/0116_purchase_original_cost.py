"""A purchase keeps what was paid beside its cost in EUR (#269).

``stock_transactions.unit_cost`` and ``total_cost`` were stored as typed, in
the transaction's ``currency``, and added up as EUR: 10 kg at 50 CZK put 500 on
the value of the stock. From here on both are in EUR, and two new columns hold
what was paid in ``currency``.

The rows in another currency are certainly wrong as EUR, so their price moves
to the new columns and the EUR ones are left empty: this migration does not
know the rate of the day they were bought. The app asks the ECB for it when it
starts (``modules/purchase_currency.py``). A price of 0 is 0 in EUR as well.

Safe to re-run. The downgrade puts what was paid back where it was.

Revision ID: 0116_purchase_original_cost
Revises: 0115_session_version
Create Date: 2026-12-26
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0116_purchase_original_cost"
down_revision = "0115_session_version"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

COLUMNS = {
    "original_unit_cost": sa.Numeric(14, 8),
    "original_total_cost": sa.Numeric(10, 2),
}


def _missing() -> list:
    there = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("stock_transactions")}
    return [name for name in COLUMNS if name not in there]


def upgrade() -> None:
    missing = _missing()
    if missing:
        with op.batch_alter_table("stock_transactions") as batch:
            for name in missing:
                batch.add_column(sa.Column(name, COLUMNS[name], nullable=True))
    moved = op.get_bind().execute(sa.text(
        "UPDATE stock_transactions SET "
        "original_unit_cost = unit_cost, original_total_cost = total_cost, "
        "unit_cost = CASE WHEN unit_cost = 0 THEN 0 END, "
        "total_cost = CASE WHEN total_cost = 0 THEN 0 END "
        "WHERE UPPER(TRIM(COALESCE(currency, ''))) NOT IN ('', 'EUR') "
        "AND original_unit_cost IS NULL AND original_total_cost IS NULL "
        "AND (unit_cost IS NOT NULL OR total_cost IS NOT NULL)"
    )).rowcount
    if moved:
        log.info("0116: %d purchases in another currency are no longer counted as EUR", moved)


def downgrade() -> None:
    if _missing():
        return
    op.get_bind().execute(sa.text(
        "UPDATE stock_transactions SET "
        "unit_cost = original_unit_cost, total_cost = original_total_cost "
        "WHERE original_unit_cost IS NOT NULL OR original_total_cost IS NOT NULL"
    ))
    with op.batch_alter_table("stock_transactions") as batch:
        for name in COLUMNS:
            batch.drop_column(name)
