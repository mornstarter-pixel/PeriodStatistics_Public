"""extend task bot pricing config

Revision ID: 20260228_0014
Revises: 20260226_0013
Create Date: 2026-02-28 10:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260228_0014"
down_revision: Union[str, Sequence[str], None] = "20260226_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return False
    return any(col.get("name") == column_name for col in inspector.get_columns(table_name))


def _add_column_if_missing(table_name: str, column: sa.Column) -> None:
    if not _has_column(table_name, column.name):
        op.add_column(table_name, column)


def upgrade() -> None:
    if not _has_table("bot_control_config"):
        return
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_base_odds_l2", sa.Float(), nullable=False, server_default="1.2"),
    )
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_base_odds_l5", sa.Float(), nullable=False, server_default="1.55"),
    )
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_base_odds_l9", sa.Float(), nullable=False, server_default="2.3"),
    )
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_prompt_l2", sa.Text(), nullable=False, server_default="短时、路径清晰、可直接验收的任务"),
    )
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_prompt_l5", sa.Text(), nullable=False, server_default="需要持续专注和中等复杂度执行的任务"),
    )
    _add_column_if_missing(
        "bot_control_config",
        sa.Column("task_bot_prompt_l9", sa.Text(), nullable=False, server_default="高难度、高不确定性、验收成本高的任务"),
    )


def downgrade() -> None:
    for name in (
        "task_bot_prompt_l9",
        "task_bot_prompt_l5",
        "task_bot_prompt_l2",
        "task_bot_base_odds_l9",
        "task_bot_base_odds_l5",
        "task_bot_base_odds_l2",
    ):
        if _has_column("bot_control_config", name):
            op.drop_column("bot_control_config", name)
