"""add analytics assistant context messages

Revision ID: 20260224_0009
Revises: 20260224_0008
Create Date: 2026-02-24 22:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260224_0009"
down_revision: Union[str, Sequence[str], None] = "20260224_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(name)


def _has_index(table: str, index_name: str) -> bool:
    if not _has_table(table):
        return False
    inspector = sa.inspect(op.get_bind())
    return index_name in {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    if not _has_table("analytics_assistant_messages"):
        op.create_table(
            "analytics_assistant_messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("chart_specs_json", sa.Text(), nullable=True),
            sa.Column("suggested_questions_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("analytics_assistant_messages", op.f("ix_analytics_assistant_messages_id")):
        op.create_index(op.f("ix_analytics_assistant_messages_id"), "analytics_assistant_messages", ["id"], unique=False)
    if not _has_index("analytics_assistant_messages", op.f("ix_analytics_assistant_messages_user_id")):
        op.create_index(
            op.f("ix_analytics_assistant_messages_user_id"),
            "analytics_assistant_messages",
            ["user_id"],
            unique=False,
        )
    if not _has_index("analytics_assistant_messages", op.f("ix_analytics_assistant_messages_role")):
        op.create_index(op.f("ix_analytics_assistant_messages_role"), "analytics_assistant_messages", ["role"], unique=False)
    if not _has_index("analytics_assistant_messages", op.f("ix_analytics_assistant_messages_created_at")):
        op.create_index(
            op.f("ix_analytics_assistant_messages_created_at"),
            "analytics_assistant_messages",
            ["created_at"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_analytics_assistant_messages_created_at"), table_name="analytics_assistant_messages")
    op.drop_index(op.f("ix_analytics_assistant_messages_role"), table_name="analytics_assistant_messages")
    op.drop_index(op.f("ix_analytics_assistant_messages_user_id"), table_name="analytics_assistant_messages")
    op.drop_index(op.f("ix_analytics_assistant_messages_id"), table_name="analytics_assistant_messages")
    op.drop_table("analytics_assistant_messages")
