"""A fermentation step can last half a day (#275).

``fermentation_steps.duration_days`` and ``ramp_days`` were whole numbers, so
a Brewfather step of 3.5 days became 3. No stored value changes: a 3 may have
been a 3.

The downgrade rounds half days to the nearest whole day and logs how many
steps that changes.

Revision ID: 0117_half_days
Revises: 0116_purchase_original_cost
Create Date: 2026-12-26
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0117_half_days"
down_revision = "0116_purchase_original_cost"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "fermentation_steps"
COLUMNS = ("duration_days", "ramp_days")


def _change(old: type, new: type) -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(TABLE):
        return
    found = [
        column["name"]
        for column in insp.get_columns(TABLE)
        if column["name"] in COLUMNS and isinstance(column["type"], old)
    ]
    if not found:
        return
    with op.batch_alter_table(TABLE) as batch:
        for name in found:
            batch.alter_column(name, existing_type=old(), type_=new())


def upgrade() -> None:
    _change(sa.Integer, sa.Float)


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    for name in COLUMNS:
        rounded = bind.execute(
            sa.text(
                f"UPDATE {TABLE} SET {name} = round({name}) "  # nosec B608 # names are constants of this file
                f"WHERE {name} <> round({name})"
            )
        ).rowcount
        if rounded:
            log.info("0117 downgrade: %s of %s steps rounded to whole days", name, rounded)
    _change(sa.Float, sa.Integer)
