"""bestellungen table

Revision ID: bestellung_0001
Revises:
Create Date: 2025-01-01 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "bestellung_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = "bestellung"
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bestellungen",
        sa.Column("bestellnummer", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=False),
        sa.Column("bestelldatum", sa.Date(), nullable=False),
        sa.Column("warengruppe", sqlmodel.sql.sqltypes.AutoString(length=200), nullable=False),
        sa.Column("bestellwert", sa.Numeric(14, 2), nullable=False),
        sa.Column("menge", sa.Integer(), nullable=True),
        sa.Column("lieferant", sqlmodel.sql.sqltypes.AutoString(length=200), nullable=True),
        sa.PrimaryKeyConstraint("bestellnummer"),
    )
    op.create_index(op.f("ix_bestellungen_bestelldatum"), "bestellungen", ["bestelldatum"], unique=False)
    op.create_index(op.f("ix_bestellungen_warengruppe"), "bestellungen", ["warengruppe"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_bestellungen_warengruppe"), table_name="bestellungen")
    op.drop_index(op.f("ix_bestellungen_bestelldatum"), table_name="bestellungen")
    op.drop_table("bestellungen")
