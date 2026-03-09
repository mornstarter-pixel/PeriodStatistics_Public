"""add task bot cap odds anchors

Revision ID: 20260228_0015
Revises: 20260228_0014
Create Date: 2026-02-28 13:10:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260228_0015"
down_revision: Union[str, Sequence[str], None] = "20260228_0014"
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


def upgrade() -> None:
    if not _has_table("bot_control_config"):
        return

    if not _has_column("bot_control_config", "task_bot_cap_odds_l2"):
        op.add_column(
            "bot_control_config",
            sa.Column("task_bot_cap_odds_l2", sa.Float(), nullable=False, server_default="1.6"),
        )
    if not _has_column("bot_control_config", "task_bot_cap_odds_l5"):
        op.add_column(
            "bot_control_config",
            sa.Column("task_bot_cap_odds_l5", sa.Float(), nullable=False, server_default="2.2"),
        )
    if not _has_column("bot_control_config", "task_bot_cap_odds_l9"):
        op.add_column(
            "bot_control_config",
            sa.Column("task_bot_cap_odds_l9", sa.Float(), nullable=False, server_default="3.2"),
        )

    op.execute(
        sa.text(
            "UPDATE bot_control_config "
            "SET task_bot_cap_odds_l2 = CASE "
            "WHEN task_bot_cap_odds_l2 IS NULL OR task_bot_cap_odds_l2 < task_bot_base_odds_l2 "
            "THEN task_bot_base_odds_l2 ELSE task_bot_cap_odds_l2 END"
        )
    )
    op.execute(
        sa.text(
            "UPDATE bot_control_config "
            "SET task_bot_cap_odds_l5 = CASE "
            "WHEN task_bot_cap_odds_l5 IS NULL OR task_bot_cap_odds_l5 < task_bot_base_odds_l5 "
            "THEN task_bot_base_odds_l5 ELSE task_bot_cap_odds_l5 END"
        )
    )
    op.execute(
        sa.text(
            "UPDATE bot_control_config "
            "SET task_bot_cap_odds_l9 = CASE "
            "WHEN task_bot_cap_odds_l9 IS NULL OR task_bot_cap_odds_l9 < task_bot_base_odds_l9 "
            "THEN task_bot_base_odds_l9 ELSE task_bot_cap_odds_l9 END"
        )
    )


def downgrade() -> None:
    if _has_column("bot_control_config", "task_bot_cap_odds_l9"):
        op.drop_column("bot_control_config", "task_bot_cap_odds_l9")
    if _has_column("bot_control_config", "task_bot_cap_odds_l5"):
        op.drop_column("bot_control_config", "task_bot_cap_odds_l5")
    if _has_column("bot_control_config", "task_bot_cap_odds_l2"):
        op.drop_column("bot_control_config", "task_bot_cap_odds_l2")
