"""add task bot max submission rounds

Revision ID: 20260226_0013
Revises: 20260226_0012
Create Date: 2026-02-26 13:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260226_0013"
down_revision: Union[str, Sequence[str], None] = "20260226_0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return False
    columns = inspector.get_columns(table_name)
    return any(col.get("name") == column_name for col in columns)


def upgrade() -> None:
    if not _has_table("bot_control_config"):
        return
    if not _has_column("bot_control_config", "task_bot_max_submission_rounds"):
        op.add_column(
            "bot_control_config",
            sa.Column("task_bot_max_submission_rounds", sa.Integer(), nullable=False, server_default="3"),
        )
    op.execute(
        sa.text(
            "UPDATE bot_control_config "
            "SET task_bot_max_submission_rounds = 3 "
            "WHERE task_bot_max_submission_rounds IS NULL OR task_bot_max_submission_rounds < 1"
        )
    )


def downgrade() -> None:
    if _has_column("bot_control_config", "task_bot_max_submission_rounds"):
        op.drop_column("bot_control_config", "task_bot_max_submission_rounds")
