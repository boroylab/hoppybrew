"""A batch keeps the plan it was fermented with: ``batches.fermentation_plan`` (#359).

A copy of the fermentation profile, written when the profile is changed or
deleted after the batch has started (``modules/batch_plan``). Empty means the
profile has not changed since, so nothing is written here.

The downgrade drops the column: those batches show their profile as it is now.

Revision ID: 0131_batch_fermentation_plan
Revises: 0130_catalogue_products
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0131_batch_fermentation_plan"
down_revision = "0130_catalogue_products"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("batches")
    return any(column["name"] == "fermentation_plan" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column("batches", sa.Column("fermentation_plan", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("batches") as batch:
            batch.drop_column("fermentation_plan")
