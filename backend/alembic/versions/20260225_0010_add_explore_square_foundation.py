"""add explore square foundation tables

Revision ID: 20260225_0010
Revises: 20260224_0009
Create Date: 2026-02-25 10:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260225_0010"
down_revision: Union[str, Sequence[str], None] = "20260224_0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def _has_column(table: str, column: str) -> bool:
    if not _has_table(table):
        return False
    inspector = sa.inspect(op.get_bind())
    return column in {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    if _has_table("token_pool") and not _has_column("token_pool", "burned_total"):
        op.add_column("token_pool", sa.Column("burned_total", sa.Float(), nullable=False, server_default="0"))

    if not _has_table("token_burn_records"):
        op.create_table(
            "token_burn_records",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("reason", sa.String(length=500), nullable=False),
            sa.Column("created_by_user_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_token_burn_records_id"), "token_burn_records", ["id"], unique=False)
        op.create_index(op.f("ix_token_burn_records_user_id"), "token_burn_records", ["user_id"], unique=False)
        op.create_index(op.f("ix_token_burn_records_created_at"), "token_burn_records", ["created_at"], unique=False)

    if not _has_table("user_action_events"):
        op.create_table(
            "user_action_events",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("event_type", sa.String(length=80), nullable=False),
            sa.Column("event_date", sa.Date(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "event_type", "event_date", name="uq_user_action_event_daily"),
        )
        op.create_index(op.f("ix_user_action_events_id"), "user_action_events", ["id"], unique=False)
        op.create_index(op.f("ix_user_action_events_user_id"), "user_action_events", ["user_id"], unique=False)
        op.create_index(op.f("ix_user_action_events_event_type"), "user_action_events", ["event_type"], unique=False)
        op.create_index(op.f("ix_user_action_events_event_date"), "user_action_events", ["event_date"], unique=False)
        op.create_index(op.f("ix_user_action_events_created_at"), "user_action_events", ["created_at"], unique=False)

    if not _has_table("explore_tasks"):
        op.create_table(
            "explore_tasks",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("description", sa.String(length=2000), nullable=True),
            sa.Column("stake_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("reward_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("stake_collected", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("reward_paid", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("stake_refunded", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_explore_tasks_id"), "explore_tasks", ["id"], unique=False)
        op.create_index(op.f("ix_explore_tasks_user_id"), "explore_tasks", ["user_id"], unique=False)
        op.create_index(op.f("ix_explore_tasks_status"), "explore_tasks", ["status"], unique=False)
        op.create_index(op.f("ix_explore_tasks_created_at"), "explore_tasks", ["created_at"], unique=False)


def downgrade() -> None:
    if _has_table("explore_tasks"):
        op.drop_index(op.f("ix_explore_tasks_created_at"), table_name="explore_tasks")
        op.drop_index(op.f("ix_explore_tasks_status"), table_name="explore_tasks")
        op.drop_index(op.f("ix_explore_tasks_user_id"), table_name="explore_tasks")
        op.drop_index(op.f("ix_explore_tasks_id"), table_name="explore_tasks")
        op.drop_table("explore_tasks")

    if _has_table("user_action_events"):
        op.drop_index(op.f("ix_user_action_events_created_at"), table_name="user_action_events")
        op.drop_index(op.f("ix_user_action_events_event_date"), table_name="user_action_events")
        op.drop_index(op.f("ix_user_action_events_event_type"), table_name="user_action_events")
        op.drop_index(op.f("ix_user_action_events_user_id"), table_name="user_action_events")
        op.drop_index(op.f("ix_user_action_events_id"), table_name="user_action_events")
        op.drop_table("user_action_events")

    if _has_table("token_burn_records"):
        op.drop_index(op.f("ix_token_burn_records_created_at"), table_name="token_burn_records")
        op.drop_index(op.f("ix_token_burn_records_user_id"), table_name="token_burn_records")
        op.drop_index(op.f("ix_token_burn_records_id"), table_name="token_burn_records")
        op.drop_table("token_burn_records")

    if _has_table("token_pool") and _has_column("token_pool", "burned_total"):
        op.drop_column("token_pool", "burned_total")
