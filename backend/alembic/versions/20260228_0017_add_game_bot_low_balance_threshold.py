"""add game bot low-balance threshold and raise default wallet cap

Revision ID: 20260228_0017
Revises: 20260228_0016
Create Date: 2026-02-28 23:55:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260228_0017"
down_revision: Union[str, Sequence[str], None] = "20260228_0016"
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

    if not _has_column("bot_control_config", "game_bot_low_balance_threshold"):
        op.add_column(
            "bot_control_config",
            sa.Column("game_bot_low_balance_threshold", sa.Float(), nullable=False, server_default="50"),
        )

    # Align current system baseline to 200 wallet cap for game bot.
    op.execute("UPDATE bot_control_config SET game_bot_wallet_cap = 200 WHERE game_bot_wallet_cap < 200")


def downgrade() -> None:
    if _has_table("bot_control_config") and _has_column("bot_control_config", "game_bot_low_balance_threshold"):
        op.drop_column("bot_control_config", "game_bot_low_balance_threshold")
