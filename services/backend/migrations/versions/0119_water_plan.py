"""The water figures typed on the planning page are kept with the batch (#280).

``batches.water_plan`` holds what the brewer typed on the Water card and
nothing that was worked out, so a batch where nothing was typed has NULL, and
so has every batch from before this.

The downgrade drops the column, and what was typed with it.

Revision ID: 0119_water_plan
Revises: 0117_half_days
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0119_water_plan"
down_revision = "0117_half_days"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("batches")
    return any(column["name"] == "water_plan" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column("batches", sa.Column("water_plan", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("batches") as batch:
            batch.drop_column("water_plan")
