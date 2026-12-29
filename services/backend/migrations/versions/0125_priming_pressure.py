"""The fermenter's pressure on the priming record.

A beer fermented under pressure holds more CO2 when it is bottled, and the
priming sum only knew its temperature: at 20 C and 1 bar the sugar for 2.4
volumes gave 3.2. Empty for every batch there is, which is "not known": the
readings and the fermentation plan are asked then.

Revision ID: 0125_priming_pressure
Revises: 0124_mash_tun_loss
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0125_priming_pressure"
down_revision = "0124_mash_tun_loss"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("batches")
    return any(column["name"] == "priming_pressure_psi" for column in columns)


def upgrade() -> None:
    if not _has_column():
        op.add_column("batches", sa.Column("priming_pressure_psi", sa.Float(), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("batches") as batch:
            batch.drop_column("priming_pressure_psi")
