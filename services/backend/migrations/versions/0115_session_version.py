"""A number per account that ends its sign-ins when it goes up.

Existing accounts start at 0, and a sign-in from before this counts as 0, so
nobody is signed out by the update.

Revision ID: 0115_session_version
Revises: 0114_shared_water
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0115_session_version"
down_revision = "0114_shared_water"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("user")
    return any(column["name"] == "session_version" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column(
            "user",
            sa.Column("session_version", sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("user") as batch:
            batch.drop_column("session_version")
