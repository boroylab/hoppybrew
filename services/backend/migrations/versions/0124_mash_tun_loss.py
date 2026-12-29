"""The water that is left behind in the mash tun, apart from the dead space (#310).

``equipment.lauter_deadspace`` holds two different things. A Brewfather import
puts its ``mashTunDeadSpace`` there: on an all-in-one kettle the water under
the malt pipe, which reaches the boil. The old form asked for it as a loss, and
filled in 2.5 L by itself. Nothing in a row says which one it is, so no value
is copied: ``mash_tun_loss`` starts empty, and only that one goes into the
water plan.

The downgrade drops the column, and what was typed in it.

Revision ID: 0124_mash_tun_loss
Revises: 0119_water_plan
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0124_mash_tun_loss"
down_revision = "0119_water_plan"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("equipment")
    return any(column["name"] == "mash_tun_loss" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column("equipment", sa.Column("mash_tun_loss", sa.Float(), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("equipment") as batch:
            batch.drop_column("mash_tun_loss")
