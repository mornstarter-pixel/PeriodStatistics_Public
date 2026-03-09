"""add period_observed to daily

Revision ID: 20260223_0005
Revises: 20260223_0004
Create Date: 2026-02-23 06:20:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260223_0005"
down_revision: Union[str, Sequence[str], None] = "20260223_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("daily", sa.Column("period_observed", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("daily", "period_observed")

