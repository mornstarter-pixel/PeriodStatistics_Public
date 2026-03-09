"""add game bot config and ladder game sessions

Revision ID: 20260228_0016
Revises: 20260228_0015
Create Date: 2026-02-28 22:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260228_0016"
down_revision: Union[str, Sequence[str], None] = "20260228_0015"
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


def _has_index(table_name: str, index_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return False
    return any(idx.get("name") == index_name for idx in inspector.get_indexes(table_name))


def upgrade() -> None:
    if _has_table("bot_control_config"):
        if not _has_column("bot_control_config", "game_bot_daily_topup"):
            op.add_column(
                "bot_control_config",
                sa.Column("game_bot_daily_topup", sa.Float(), nullable=False, server_default="10"),
            )
        if not _has_column("bot_control_config", "game_bot_wallet_cap"):
            op.add_column(
                "bot_control_config",
                sa.Column("game_bot_wallet_cap", sa.Float(), nullable=False, server_default="50"),
            )

    if not _has_table("explore_game_sessions"):
        op.create_table(
            "explore_game_sessions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("game_id", sa.String(length=50), nullable=False, server_default="ladder_v1"),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column("bet_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("max_steps", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("house_return", sa.Float(), nullable=False, server_default="0.99"),
            sa.Column("commit_hash", sa.String(length=128), nullable=False),
            sa.Column("server_seed", sa.String(length=128), nullable=False),
            sa.Column("nonce_start", sa.Integer(), nullable=False),
            sa.Column("history_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("theme", sa.String(length=80), nullable=True),
            sa.Column("payout", sa.Float(), nullable=False, server_default="0"),
            sa.Column("cashout_step", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if _has_table("explore_game_sessions"):
        if not _has_index("explore_game_sessions", "ix_explore_game_sessions_id"):
            op.create_index("ix_explore_game_sessions_id", "explore_game_sessions", ["id"], unique=False)
        if not _has_index("explore_game_sessions", "ix_explore_game_sessions_game_id"):
            op.create_index("ix_explore_game_sessions_game_id", "explore_game_sessions", ["game_id"], unique=False)
        if not _has_index("explore_game_sessions", "ix_explore_game_sessions_user_id"):
            op.create_index("ix_explore_game_sessions_user_id", "explore_game_sessions", ["user_id"], unique=False)
        if not _has_index("explore_game_sessions", "ix_explore_game_sessions_status"):
            op.create_index("ix_explore_game_sessions_status", "explore_game_sessions", ["status"], unique=False)
        if not _has_index("explore_game_sessions", "ix_explore_game_sessions_created_at"):
            op.create_index("ix_explore_game_sessions_created_at", "explore_game_sessions", ["created_at"], unique=False)


def downgrade() -> None:
    if _has_table("explore_game_sessions"):
        if _has_index("explore_game_sessions", "ix_explore_game_sessions_created_at"):
            op.drop_index("ix_explore_game_sessions_created_at", table_name="explore_game_sessions")
        if _has_index("explore_game_sessions", "ix_explore_game_sessions_status"):
            op.drop_index("ix_explore_game_sessions_status", table_name="explore_game_sessions")
        if _has_index("explore_game_sessions", "ix_explore_game_sessions_user_id"):
            op.drop_index("ix_explore_game_sessions_user_id", table_name="explore_game_sessions")
        if _has_index("explore_game_sessions", "ix_explore_game_sessions_game_id"):
            op.drop_index("ix_explore_game_sessions_game_id", table_name="explore_game_sessions")
        if _has_index("explore_game_sessions", "ix_explore_game_sessions_id"):
            op.drop_index("ix_explore_game_sessions_id", table_name="explore_game_sessions")
        op.drop_table("explore_game_sessions")

    if _has_table("bot_control_config"):
        if _has_column("bot_control_config", "game_bot_wallet_cap"):
            op.drop_column("bot_control_config", "game_bot_wallet_cap")
        if _has_column("bot_control_config", "game_bot_daily_topup"):
            op.drop_column("bot_control_config", "game_bot_daily_topup")
