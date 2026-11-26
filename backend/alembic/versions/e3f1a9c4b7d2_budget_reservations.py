"""budget reservations (atomic budget admission)

Revision ID: e3f1a9c4b7d2
Revises: d8e5a3c7f9b2
Create Date: 2026-11-26 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e3f1a9c4b7d2"
down_revision: Union[str, None] = "d8e5a3c7f9b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "budget_reservations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("consumer", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(24, 10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_budget_reservations_consumer"), "budget_reservations", ["consumer"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_budget_reservations_consumer"), table_name="budget_reservations")
    op.drop_table("budget_reservations")
