"""add diet_items to daily

Revision ID: 20260223_0004
Revises: 20260223_0003
Create Date: 2026-02-23 03:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260223_0004"
down_revision: Union[str, Sequence[str], None] = "20260223_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("daily", sa.Column("diet_items", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("daily", "diet_items")
