"""add finance pool system

Revision ID: 20260224_0007
Revises: 20260223_0006
Create Date: 2026-02-24 12:00:00.000000
"""

from typing import Sequence, Union
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision: str = "20260224_0007"
down_revision: Union[str, Sequence[str], None] = "20260223_0006"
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


def _has_index(table: str, index_name: str) -> bool:
    if not _has_table(table):
        return False
    inspector = sa.inspect(op.get_bind())
    return index_name in {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    if not _has_column("users", "is_finance_only"):
        op.add_column(
            "users",
            sa.Column("is_finance_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if not _has_table("token_pool"):
        op.create_table(
            "token_pool",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    op.execute(
        sa.text(
            "INSERT INTO token_pool (id, balance, updated_at) "
            "SELECT 1, 0, :now WHERE NOT EXISTS (SELECT 1 FROM token_pool WHERE id = 1)"
        ).bindparams(now=datetime.now(timezone.utc))
    )

    if not _has_table("token_pool_ledger"):
        op.create_table(
            "token_pool_ledger",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("action", sa.String(length=50), nullable=False),
            sa.Column("delta", sa.Integer(), nullable=False),
            sa.Column("balance_after", sa.Integer(), nullable=False),
            sa.Column("counterparty_user_id", sa.Integer(), nullable=True),
            sa.Column("reason", sa.String(length=500), nullable=False),
            sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["counterparty_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["created_by_admin_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("token_pool_ledger", op.f("ix_token_pool_ledger_id")):
        op.create_index(op.f("ix_token_pool_ledger_id"), "token_pool_ledger", ["id"], unique=False)
    if not _has_index("token_pool_ledger", op.f("ix_token_pool_ledger_action")):
        op.create_index(op.f("ix_token_pool_ledger_action"), "token_pool_ledger", ["action"], unique=False)
    if not _has_index("token_pool_ledger", op.f("ix_token_pool_ledger_counterparty_user_id")):
        op.create_index(
            op.f("ix_token_pool_ledger_counterparty_user_id"),
            "token_pool_ledger",
            ["counterparty_user_id"],
            unique=False,
        )
    if not _has_index("token_pool_ledger", op.f("ix_token_pool_ledger_created_at")):
        op.create_index(op.f("ix_token_pool_ledger_created_at"), "token_pool_ledger", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_token_pool_ledger_created_at"), table_name="token_pool_ledger")
    op.drop_index(op.f("ix_token_pool_ledger_counterparty_user_id"), table_name="token_pool_ledger")
    op.drop_index(op.f("ix_token_pool_ledger_action"), table_name="token_pool_ledger")
    op.drop_index(op.f("ix_token_pool_ledger_id"), table_name="token_pool_ledger")
    op.drop_table("token_pool_ledger")
    op.drop_table("token_pool")
    op.drop_column("users", "is_finance_only")
