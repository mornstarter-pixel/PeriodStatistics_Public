"""rebuild explore task as betting contract workflow

Revision ID: 20260225_0011
Revises: 20260225_0010
Create Date: 2026-02-25 13:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260225_0011"
down_revision: Union[str, Sequence[str], None] = "20260225_0010"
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


def _ensure_column(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def upgrade() -> None:
    if _has_table("explore_tasks"):
        _ensure_column("explore_tasks", sa.Column("deadline_hours", sa.Integer(), nullable=False, server_default="24"))
        _ensure_column("explore_tasks", sa.Column("desired_odds", sa.Float(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("offered_stake", sa.Float(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("offered_odds", sa.Float(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("max_profit_cap", sa.Float(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("verification_requirements_json", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("milestones_json", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("special_clauses_json", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("house_interpretation", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("house_risk_assessment", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("house_negotiation_message", sa.Text(), nullable=True))
        _ensure_column(
            "explore_tasks",
            sa.Column("ready_to_finalize", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        _ensure_column("explore_tasks", sa.Column("negotiation_round", sa.Integer(), nullable=False, server_default="0"))
        _ensure_column(
            "explore_tasks",
            sa.Column("negotiation_max_rounds", sa.Integer(), nullable=False, server_default="4"),
        )
        _ensure_column(
            "explore_tasks",
            sa.Column("reserved_profit_amount", sa.Float(), nullable=False, server_default="0"),
        )
        _ensure_column("explore_tasks", sa.Column("contract_finalized_at", sa.DateTime(timezone=True), nullable=True))
        _ensure_column("explore_tasks", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True))
        _ensure_column("explore_tasks", sa.Column("submitted_evidence", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("completion_ratio", sa.Float(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("settlement_result", sa.String(length=30), nullable=True))
        _ensure_column(
            "explore_tasks",
            sa.Column("settlement_refund_amount", sa.Float(), nullable=False, server_default="0"),
        )
        _ensure_column(
            "explore_tasks",
            sa.Column("settlement_profit_amount", sa.Float(), nullable=False, server_default="0"),
        )
        _ensure_column(
            "explore_tasks",
            sa.Column("settlement_bonus_amount", sa.Float(), nullable=False, server_default="0"),
        )
        _ensure_column("explore_tasks", sa.Column("settlement_message", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("clarification_question", sa.Text(), nullable=True))
        _ensure_column("explore_tasks", sa.Column("clarification_answer", sa.Text(), nullable=True))
        _ensure_column(
            "explore_tasks",
            sa.Column("clarification_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if not _has_table("explore_task_turns"):
        op.create_table(
            "explore_task_turns",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("phase", sa.String(length=30), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("structured_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["task_id"], ["explore_tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_explore_task_turns_id"), "explore_task_turns", ["id"], unique=False)
        op.create_index(op.f("ix_explore_task_turns_task_id"), "explore_task_turns", ["task_id"], unique=False)
        op.create_index(op.f("ix_explore_task_turns_user_id"), "explore_task_turns", ["user_id"], unique=False)
        op.create_index(op.f("ix_explore_task_turns_created_at"), "explore_task_turns", ["created_at"], unique=False)


def downgrade() -> None:
    if _has_table("explore_task_turns"):
        op.drop_index(op.f("ix_explore_task_turns_created_at"), table_name="explore_task_turns")
        op.drop_index(op.f("ix_explore_task_turns_user_id"), table_name="explore_task_turns")
        op.drop_index(op.f("ix_explore_task_turns_task_id"), table_name="explore_task_turns")
        op.drop_index(op.f("ix_explore_task_turns_id"), table_name="explore_task_turns")
        op.drop_table("explore_task_turns")

