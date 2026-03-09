"""add event-sourced token ledger extensions and equity projection tables

Revision ID: 20260301_0019
Revises: 20260228_0018
Create Date: 2026-03-01 12:10:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260301_0019"
down_revision: Union[str, Sequence[str], None] = "20260228_0018"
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
    if _has_table("users") and not _has_column("users", "tz_iana"):
        op.add_column("users", sa.Column("tz_iana", sa.String(length=64), nullable=False, server_default="America/Los_Angeles"))

    if _has_table("token_ledger"):
        if not _has_column("token_ledger", "event_type"):
            op.add_column("token_ledger", sa.Column("event_type", sa.String(length=64), nullable=False, server_default="GENERIC"))
        if not _has_column("token_ledger", "event_id"):
            op.add_column("token_ledger", sa.Column("event_id", sa.String(length=64), nullable=True))
        if not _has_column("token_ledger", "source"):
            op.add_column("token_ledger", sa.Column("source", sa.String(length=32), nullable=False, server_default="system"))
        if not _has_column("token_ledger", "occurred_at_utc"):
            op.add_column("token_ledger", sa.Column("occurred_at_utc", sa.DateTime(timezone=True), nullable=True))
            op.execute(sa.text("UPDATE token_ledger SET occurred_at_utc = created_at WHERE occurred_at_utc IS NULL"))
        if not _has_column("token_ledger", "recorded_at_utc"):
            op.add_column("token_ledger", sa.Column("recorded_at_utc", sa.DateTime(timezone=True), nullable=True))
            op.execute(sa.text("UPDATE token_ledger SET recorded_at_utc = created_at WHERE recorded_at_utc IS NULL"))
        if not _has_column("token_ledger", "revision_of"):
            op.add_column("token_ledger", sa.Column("revision_of", sa.Integer(), nullable=True))
        if not _has_column("token_ledger", "idempotency_key"):
            op.add_column("token_ledger", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        if not _has_column("token_ledger", "metadata"):
            op.add_column("token_ledger", sa.Column("metadata", sa.Text(), nullable=False, server_default="{}"))

        if not _has_index("token_ledger", "ix_token_ledger_event_type"):
            op.create_index("ix_token_ledger_event_type", "token_ledger", ["event_type"], unique=False)
        if not _has_index("token_ledger", "ix_token_ledger_event_id"):
            op.create_index("ix_token_ledger_event_id", "token_ledger", ["event_id"], unique=False)
        if not _has_index("token_ledger", "ix_token_ledger_occurred_at_utc"):
            op.create_index("ix_token_ledger_occurred_at_utc", "token_ledger", ["occurred_at_utc"], unique=False)
        if not _has_index("token_ledger", "ix_token_ledger_recorded_at_utc"):
            op.create_index("ix_token_ledger_recorded_at_utc", "token_ledger", ["recorded_at_utc"], unique=False)
        if not _has_index("token_ledger", "ix_token_ledger_revision_of"):
            op.create_index("ix_token_ledger_revision_of", "token_ledger", ["revision_of"], unique=False)
        if not _has_index("token_ledger", "ix_token_ledger_idempotency_key"):
            op.create_index("ix_token_ledger_idempotency_key", "token_ledger", ["idempotency_key"], unique=True)

    if not _has_table("wallet_balances"):
        op.create_table(
            "wallet_balances",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("wallet_id", sa.String(length=64), nullable=False, server_default="main"),
            sa.Column("currency", sa.String(length=16), nullable=False, server_default="TOKEN"),
            sa.Column("balance", sa.Float(), nullable=False, server_default="0"),
            sa.Column("last_entry_id", sa.Integer(), nullable=True),
            sa.Column("last_occurred_utc", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id", "wallet_id", "currency"),
        )
    if not _has_index("wallet_balances", "ix_wallet_balances_last_entry_id"):
        op.create_index("ix_wallet_balances_last_entry_id", "wallet_balances", ["last_entry_id"], unique=False)

    if not _has_table("equity_series_points"):
        op.create_table(
            "equity_series_points",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("wallet_id", sa.String(length=64), nullable=False, server_default="main"),
            sa.Column("currency", sa.String(length=16), nullable=False, server_default="TOKEN"),
            sa.Column("bucket_size_sec", sa.Integer(), nullable=False),
            sa.Column("bucket_start_utc", sa.DateTime(timezone=True), nullable=False),
            sa.Column("close_balance", sa.Float(), nullable=False),
            sa.Column("open_balance", sa.Float(), nullable=True),
            sa.Column("high_balance", sa.Float(), nullable=True),
            sa.Column("low_balance", sa.Float(), nullable=True),
            sa.Column("last_entry_id", sa.Integer(), nullable=True),
            sa.Column("last_occurred_utc", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id", "wallet_id", "currency", "bucket_size_sec", "bucket_start_utc"),
        )
    if not _has_index("equity_series_points", "ix_equity_series_points_user_bucket_start"):
        op.create_index(
            "ix_equity_series_points_user_bucket_start",
            "equity_series_points",
            ["user_id", "bucket_size_sec", "bucket_start_utc"],
            unique=False,
        )
    if not _has_index("equity_series_points", "ix_equity_series_points_last_entry_id"):
        op.create_index("ix_equity_series_points_last_entry_id", "equity_series_points", ["last_entry_id"], unique=False)

    if _has_table("users") and _has_table("wallet_balances"):
        op.execute(
            sa.text(
                "INSERT INTO wallet_balances (user_id, wallet_id, currency, balance, updated_at_utc) "
                "SELECT u.id, 'main', 'TOKEN', COALESCE(u.token_balance, 0), CURRENT_TIMESTAMP "
                "FROM users u "
                "WHERE NOT EXISTS ("
                "  SELECT 1 FROM wallet_balances wb WHERE wb.user_id = u.id AND wb.wallet_id = 'main' AND wb.currency = 'TOKEN'"
                ")"
            )
        )


def downgrade() -> None:
    if _has_table("equity_series_points"):
        if _has_index("equity_series_points", "ix_equity_series_points_last_entry_id"):
            op.drop_index("ix_equity_series_points_last_entry_id", table_name="equity_series_points")
        if _has_index("equity_series_points", "ix_equity_series_points_user_bucket_start"):
            op.drop_index("ix_equity_series_points_user_bucket_start", table_name="equity_series_points")
        op.drop_table("equity_series_points")

    if _has_table("wallet_balances"):
        if _has_index("wallet_balances", "ix_wallet_balances_last_entry_id"):
            op.drop_index("ix_wallet_balances_last_entry_id", table_name="wallet_balances")
        op.drop_table("wallet_balances")

    if _has_table("token_ledger"):
        if _has_index("token_ledger", "ix_token_ledger_idempotency_key"):
            op.drop_index("ix_token_ledger_idempotency_key", table_name="token_ledger")
        if _has_index("token_ledger", "ix_token_ledger_revision_of"):
            op.drop_index("ix_token_ledger_revision_of", table_name="token_ledger")
        if _has_index("token_ledger", "ix_token_ledger_recorded_at_utc"):
            op.drop_index("ix_token_ledger_recorded_at_utc", table_name="token_ledger")
        if _has_index("token_ledger", "ix_token_ledger_occurred_at_utc"):
            op.drop_index("ix_token_ledger_occurred_at_utc", table_name="token_ledger")
        if _has_index("token_ledger", "ix_token_ledger_event_id"):
            op.drop_index("ix_token_ledger_event_id", table_name="token_ledger")
        if _has_index("token_ledger", "ix_token_ledger_event_type"):
            op.drop_index("ix_token_ledger_event_type", table_name="token_ledger")

    # SQLite cannot safely drop columns without table rebuild; keep backward-compatible columns in place.
