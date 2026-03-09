"""init schema

Revision ID: 20260223_0001
Revises:
Create Date: 2026-02-23 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260223_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)

    op.create_table(
        "cycles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("period_start_date", sa.Date(), nullable=False),
        sa.Column("period_end_date", sa.Date(), nullable=True),
        sa.Column("period_length", sa.Integer(), nullable=True),
        sa.Column("cycle_length", sa.Integer(), nullable=True),
        sa.Column("max_pain_score", sa.Float(), nullable=True),
        sa.Column("total_pain_days", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cycles_id"), "cycles", ["id"], unique=False)
    op.create_index(op.f("ix_cycles_period_start_date"), "cycles", ["period_start_date"], unique=False)
    op.create_index(op.f("ix_cycles_user_id"), "cycles", ["user_id"], unique=False)

    op.create_table(
        "daily",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("cycle_id", sa.Integer(), nullable=True),
        sa.Column("cycle_day", sa.Integer(), nullable=True),
        sa.Column("is_period", sa.Boolean(), nullable=False),
        sa.Column("is_premenstrual", sa.Boolean(), nullable=False),
        sa.Column("days_since_period_start", sa.Integer(), nullable=True),
        sa.Column("days_until_next_period", sa.Integer(), nullable=True),
        sa.Column("mood_score", sa.Integer(), nullable=True),
        sa.Column("stress_score", sa.Integer(), nullable=True),
        sa.Column("energy_score", sa.Integer(), nullable=True),
        sa.Column("pain_score", sa.Integer(), nullable=True),
        sa.Column("bloating", sa.Integer(), nullable=True),
        sa.Column("lower_back_pain", sa.Integer(), nullable=True),
        sa.Column("bowel_change", sa.Integer(), nullable=True),
        sa.Column("sleep_hours", sa.Float(), nullable=True),
        sa.Column("sleep_quality", sa.Integer(), nullable=True),
        sa.Column("exercise_minutes", sa.Integer(), nullable=True),
        sa.Column("exercise_intensity", sa.Integer(), nullable=True),
        sa.Column("caffeine", sa.Float(), nullable=True),
        sa.Column("high_fat", sa.Boolean(), nullable=True),
        sa.Column("high_sugar", sa.Boolean(), nullable=True),
        sa.Column("alcohol", sa.Float(), nullable=True),
        sa.Column("nsaid_mg", sa.Float(), nullable=True),
        sa.Column("symptoms", sa.String(length=255), nullable=True),
        sa.Column("medication", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.ForeignKeyConstraint(["cycle_id"], ["cycles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "date", name="uq_daily_user_date"),
    )
    op.create_index(op.f("ix_daily_date"), "daily", ["date"], unique=False)
    op.create_index(op.f("ix_daily_id"), "daily", ["id"], unique=False)
    op.create_index(op.f("ix_daily_user_id"), "daily", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_daily_user_id"), table_name="daily")
    op.drop_index(op.f("ix_daily_id"), table_name="daily")
    op.drop_index(op.f("ix_daily_date"), table_name="daily")
    op.drop_table("daily")

    op.drop_index(op.f("ix_cycles_user_id"), table_name="cycles")
    op.drop_index(op.f("ix_cycles_period_start_date"), table_name="cycles")
    op.drop_index(op.f("ix_cycles_id"), table_name="cycles")
    op.drop_table("cycles")

    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
