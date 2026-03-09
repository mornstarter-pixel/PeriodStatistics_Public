"""add mind guess daily game tables

Revision ID: 20260228_0018
Revises: 20260228_0017
Create Date: 2026-02-28 23:58:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260228_0018"
down_revision: Union[str, Sequence[str], None] = "20260228_0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def _has_index(table_name: str, index_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return False
    return any(idx.get("name") == index_name for idx in inspector.get_indexes(table_name))


def upgrade() -> None:
    if not _has_table("explore_mind_guess_rounds"):
        op.create_table(
            "explore_mind_guess_rounds",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("round_date", sa.Date(), nullable=False),
            sa.Column("question_text", sa.String(length=64), nullable=False),
            sa.Column("option_a", sa.String(length=20), nullable=False),
            sa.Column("option_b", sa.String(length=20), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("round_date", name="uq_mind_guess_round_date"),
        )
    if not _has_table("explore_mind_guess_profiles"):
        op.create_table(
            "explore_mind_guess_profiles",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("current_odds", sa.Float(), nullable=False, server_default="2.0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id"),
        )
    if not _has_table("explore_mind_guess_bets"):
        op.create_table(
            "explore_mind_guess_bets",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("round_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("seat_no", sa.Integer(), nullable=False),
            sa.Column("bet_amount", sa.Float(), nullable=False),
            sa.Column("choice", sa.String(length=1), nullable=False),
            sa.Column("prediction", sa.String(length=1), nullable=False),
            sa.Column("odds_at_bet", sa.Float(), nullable=False, server_default="2.0"),
            sa.Column("pnl", sa.Float(), nullable=True),
            sa.Column("result", sa.String(length=20), nullable=True),
            sa.Column("refunded", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["round_id"], ["explore_mind_guess_rounds.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("round_id", "user_id", name="uq_mind_guess_round_user"),
            sa.UniqueConstraint("round_id", "seat_no", name="uq_mind_guess_round_seat"),
        )
    if not _has_table("explore_mind_guess_refund_logs"):
        op.create_table(
            "explore_mind_guess_refund_logs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("round_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("reason", sa.String(length=200), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["round_id"], ["explore_mind_guess_rounds.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if _has_table("explore_mind_guess_rounds"):
        if not _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_id"):
            op.create_index("ix_explore_mind_guess_rounds_id", "explore_mind_guess_rounds", ["id"], unique=False)
        if not _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_round_date"):
            op.create_index("ix_explore_mind_guess_rounds_round_date", "explore_mind_guess_rounds", ["round_date"], unique=False)
        if not _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_status"):
            op.create_index("ix_explore_mind_guess_rounds_status", "explore_mind_guess_rounds", ["status"], unique=False)
        if not _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_created_at"):
            op.create_index("ix_explore_mind_guess_rounds_created_at", "explore_mind_guess_rounds", ["created_at"], unique=False)

    if _has_table("explore_mind_guess_bets"):
        if not _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_id"):
            op.create_index("ix_explore_mind_guess_bets_id", "explore_mind_guess_bets", ["id"], unique=False)
        if not _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_round_id"):
            op.create_index("ix_explore_mind_guess_bets_round_id", "explore_mind_guess_bets", ["round_id"], unique=False)
        if not _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_user_id"):
            op.create_index("ix_explore_mind_guess_bets_user_id", "explore_mind_guess_bets", ["user_id"], unique=False)
        if not _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_created_at"):
            op.create_index("ix_explore_mind_guess_bets_created_at", "explore_mind_guess_bets", ["created_at"], unique=False)

    if _has_table("explore_mind_guess_refund_logs"):
        if not _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_id"):
            op.create_index("ix_explore_mind_guess_refund_logs_id", "explore_mind_guess_refund_logs", ["id"], unique=False)
        if not _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_round_id"):
            op.create_index("ix_explore_mind_guess_refund_logs_round_id", "explore_mind_guess_refund_logs", ["round_id"], unique=False)
        if not _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_user_id"):
            op.create_index("ix_explore_mind_guess_refund_logs_user_id", "explore_mind_guess_refund_logs", ["user_id"], unique=False)


def downgrade() -> None:
    if _has_table("explore_mind_guess_refund_logs"):
        if _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_user_id"):
            op.drop_index("ix_explore_mind_guess_refund_logs_user_id", table_name="explore_mind_guess_refund_logs")
        if _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_round_id"):
            op.drop_index("ix_explore_mind_guess_refund_logs_round_id", table_name="explore_mind_guess_refund_logs")
        if _has_index("explore_mind_guess_refund_logs", "ix_explore_mind_guess_refund_logs_id"):
            op.drop_index("ix_explore_mind_guess_refund_logs_id", table_name="explore_mind_guess_refund_logs")
        op.drop_table("explore_mind_guess_refund_logs")

    if _has_table("explore_mind_guess_bets"):
        if _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_created_at"):
            op.drop_index("ix_explore_mind_guess_bets_created_at", table_name="explore_mind_guess_bets")
        if _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_user_id"):
            op.drop_index("ix_explore_mind_guess_bets_user_id", table_name="explore_mind_guess_bets")
        if _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_round_id"):
            op.drop_index("ix_explore_mind_guess_bets_round_id", table_name="explore_mind_guess_bets")
        if _has_index("explore_mind_guess_bets", "ix_explore_mind_guess_bets_id"):
            op.drop_index("ix_explore_mind_guess_bets_id", table_name="explore_mind_guess_bets")
        op.drop_table("explore_mind_guess_bets")

    if _has_table("explore_mind_guess_profiles"):
        op.drop_table("explore_mind_guess_profiles")

    if _has_table("explore_mind_guess_rounds"):
        if _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_created_at"):
            op.drop_index("ix_explore_mind_guess_rounds_created_at", table_name="explore_mind_guess_rounds")
        if _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_status"):
            op.drop_index("ix_explore_mind_guess_rounds_status", table_name="explore_mind_guess_rounds")
        if _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_round_date"):
            op.drop_index("ix_explore_mind_guess_rounds_round_date", table_name="explore_mind_guess_rounds")
        if _has_index("explore_mind_guess_rounds", "ix_explore_mind_guess_rounds_id"):
            op.drop_index("ix_explore_mind_guess_rounds_id", table_name="explore_mind_guess_rounds")
        op.drop_table("explore_mind_guess_rounds")
