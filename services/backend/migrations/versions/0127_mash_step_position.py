"""A mash step can be moved: ``mash_step.position`` (#357).

A step's place was its id, so one added later was always last. ``position`` is
its place among the ids of its profile's steps (``mash_step_order`` in the
model). Empty means the id itself: every row there is stays where it was, and
nothing is written here.

The downgrade drops the column: moved steps go back to the order they were
added in.

Revision ID: 0127_mash_step_position
Revises: 0126_product_search
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0127_mash_step_position"
down_revision = "0126_product_search"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("mash_step")
    return any(column["name"] == "position" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column("mash_step", sa.Column("position", sa.Integer(), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("mash_step") as batch:
            batch.drop_column("position")
