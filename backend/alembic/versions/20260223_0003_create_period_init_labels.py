"""create period_init_labels table

Revision ID: 20260223_0003
Revises: 20260223_0002
Create Date: 2026-02-23 02:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260223_0003"
down_revision: Union[str, Sequence[str], None] = "20260223_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "period_init_labels",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("is_period", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "date", name="uq_period_init_user_date"),
    )
    op.create_index(op.f("ix_period_init_labels_date"), "period_init_labels", ["date"], unique=False)
    op.create_index(op.f("ix_period_init_labels_id"), "period_init_labels", ["id"], unique=False)
    op.create_index(op.f("ix_period_init_labels_user_id"), "period_init_labels", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_period_init_labels_user_id"), table_name="period_init_labels")
    op.drop_index(op.f("ix_period_init_labels_id"), table_name="period_init_labels")
    op.drop_index(op.f("ix_period_init_labels_date"), table_name="period_init_labels")
    op.drop_table("period_init_labels")
