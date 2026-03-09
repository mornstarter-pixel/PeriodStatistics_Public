"""add phase2 account system

Revision ID: 20260223_0006
Revises: 20260223_0005
Create Date: 2026-02-23 09:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260223_0006"
down_revision: Union[str, Sequence[str], None] = "20260223_0005"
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
    if not _has_column("users", "token_balance"):
        op.add_column(
            "users",
            sa.Column("token_balance", sa.Integer(), nullable=False, server_default="0"),
        )

    if not _has_table("invite_codes"):
        op.create_table(
            "invite_codes",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=64), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
            sa.Column("used_by_user_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["created_by_admin_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["used_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("invite_codes", op.f("ix_invite_codes_id")):
        op.create_index(op.f("ix_invite_codes_id"), "invite_codes", ["id"], unique=False)
    if not _has_index("invite_codes", op.f("ix_invite_codes_code")):
        op.create_index(op.f("ix_invite_codes_code"), "invite_codes", ["code"], unique=True)

    if not _has_table("password_reset_codes"):
        op.create_table(
            "password_reset_codes",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("issued_by_admin_id", sa.Integer(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["issued_by_admin_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("password_reset_codes", op.f("ix_password_reset_codes_id")):
        op.create_index(op.f("ix_password_reset_codes_id"), "password_reset_codes", ["id"], unique=False)
    if not _has_index("password_reset_codes", op.f("ix_password_reset_codes_code")):
        op.create_index(op.f("ix_password_reset_codes_code"), "password_reset_codes", ["code"], unique=True)
    if not _has_index("password_reset_codes", op.f("ix_password_reset_codes_user_id")):
        op.create_index(op.f("ix_password_reset_codes_user_id"), "password_reset_codes", ["user_id"], unique=False)

    if not _has_table("external_api_keys"):
        op.create_table(
            "external_api_keys",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("provider", sa.String(length=50), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("secret_key", sa.String(length=255), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by_admin_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("external_api_keys", op.f("ix_external_api_keys_id")):
        op.create_index(op.f("ix_external_api_keys_id"), "external_api_keys", ["id"], unique=False)
    if not _has_index("external_api_keys", op.f("ix_external_api_keys_provider")):
        op.create_index(op.f("ix_external_api_keys_provider"), "external_api_keys", ["provider"], unique=False)

    if not _has_table("mailbox_messages"):
        op.create_table(
            "mailbox_messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("sender_id", sa.Integer(), nullable=False),
            sa.Column("receiver_id", sa.Integer(), nullable=False),
            sa.Column("content", sa.String(length=2000), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("related_token_delta", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["receiver_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("mailbox_messages", op.f("ix_mailbox_messages_id")):
        op.create_index(op.f("ix_mailbox_messages_id"), "mailbox_messages", ["id"], unique=False)
    if not _has_index("mailbox_messages", op.f("ix_mailbox_messages_sender_id")):
        op.create_index(op.f("ix_mailbox_messages_sender_id"), "mailbox_messages", ["sender_id"], unique=False)
    if not _has_index("mailbox_messages", op.f("ix_mailbox_messages_receiver_id")):
        op.create_index(op.f("ix_mailbox_messages_receiver_id"), "mailbox_messages", ["receiver_id"], unique=False)
    if not _has_index("mailbox_messages", op.f("ix_mailbox_messages_created_at")):
        op.create_index(op.f("ix_mailbox_messages_created_at"), "mailbox_messages", ["created_at"], unique=False)

    if not _has_table("token_ledger"):
        op.create_table(
            "token_ledger",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("delta", sa.Integer(), nullable=False),
            sa.Column("balance_after", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=500), nullable=False),
            sa.Column("created_by_user_id", sa.Integer(), nullable=True),
            sa.Column("message_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["message_id"], ["mailbox_messages.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not _has_index("token_ledger", op.f("ix_token_ledger_id")):
        op.create_index(op.f("ix_token_ledger_id"), "token_ledger", ["id"], unique=False)
    if not _has_index("token_ledger", op.f("ix_token_ledger_user_id")):
        op.create_index(op.f("ix_token_ledger_user_id"), "token_ledger", ["user_id"], unique=False)
    if not _has_index("token_ledger", op.f("ix_token_ledger_created_at")):
        op.create_index(op.f("ix_token_ledger_created_at"), "token_ledger", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_token_ledger_created_at"), table_name="token_ledger")
    op.drop_index(op.f("ix_token_ledger_user_id"), table_name="token_ledger")
    op.drop_index(op.f("ix_token_ledger_id"), table_name="token_ledger")
    op.drop_table("token_ledger")

    op.drop_index(op.f("ix_mailbox_messages_created_at"), table_name="mailbox_messages")
    op.drop_index(op.f("ix_mailbox_messages_receiver_id"), table_name="mailbox_messages")
    op.drop_index(op.f("ix_mailbox_messages_sender_id"), table_name="mailbox_messages")
    op.drop_index(op.f("ix_mailbox_messages_id"), table_name="mailbox_messages")
    op.drop_table("mailbox_messages")

    op.drop_index(op.f("ix_external_api_keys_provider"), table_name="external_api_keys")
    op.drop_index(op.f("ix_external_api_keys_id"), table_name="external_api_keys")
    op.drop_table("external_api_keys")

    op.drop_index(op.f("ix_password_reset_codes_user_id"), table_name="password_reset_codes")
    op.drop_index(op.f("ix_password_reset_codes_code"), table_name="password_reset_codes")
    op.drop_index(op.f("ix_password_reset_codes_id"), table_name="password_reset_codes")
    op.drop_table("password_reset_codes")

    op.drop_index(op.f("ix_invite_codes_code"), table_name="invite_codes")
    op.drop_index(op.f("ix_invite_codes_id"), table_name="invite_codes")
    op.drop_table("invite_codes")

    op.drop_column("users", "token_balance")
