"""add bot control config

Revision ID: 20260226_0012
Revises: 20260225_0011
Create Date: 2026-02-26 09:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260226_0012"
down_revision: Union[str, Sequence[str], None] = "20260225_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def upgrade() -> None:
    if not _has_table("bot_control_config"):
        op.create_table(
            "bot_control_config",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("butler_login_reward", sa.Float(), nullable=False, server_default="1.0"),
            sa.Column("butler_daily_save_reward", sa.Float(), nullable=False, server_default="4.0"),
            sa.Column("butler_topup_request", sa.Float(), nullable=False, server_default="100.0"),
            sa.Column("task_bot_daily_topup", sa.Float(), nullable=False, server_default="20.0"),
            sa.Column("task_bot_wallet_cap", sa.Float(), nullable=False, server_default="100.0"),
            sa.Column("task_bot_house_reserve_ratio", sa.Float(), nullable=False, server_default="0.25"),
            sa.Column("task_bot_min_odds", sa.Float(), nullable=False, server_default="1.01"),
            sa.Column("task_bot_max_odds", sa.Float(), nullable=False, server_default="8.0"),
            sa.Column("task_bot_max_negotiation_rounds", sa.Integer(), nullable=False, server_default="4"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    op.execute(
        sa.text(
            "INSERT INTO bot_control_config ("
            "id, butler_login_reward, butler_daily_save_reward, butler_topup_request, "
            "task_bot_daily_topup, task_bot_wallet_cap, task_bot_house_reserve_ratio, "
            "task_bot_min_odds, task_bot_max_odds, task_bot_max_negotiation_rounds, updated_at"
            ") "
            "SELECT 1, 1.0, 4.0, 100.0, 20.0, 100.0, 0.25, 1.01, 8.0, 4, CURRENT_TIMESTAMP "
            "WHERE NOT EXISTS (SELECT 1 FROM bot_control_config WHERE id = 1)"
        )
    )


def downgrade() -> None:
    if _has_table("bot_control_config"):
        op.drop_table("bot_control_config")
