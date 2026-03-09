"""support decimal vgcoin amounts

Revision ID: 20260224_0008
Revises: 20260224_0007
Create Date: 2026-02-24 20:10:00.000000
"""

from collections.abc import Iterable

from alembic import op
import sqlalchemy as sa


revision = "20260224_0008"
down_revision = "20260224_0007"
branch_labels = None
depends_on = None


def _alter_columns(columns: Iterable[tuple[str, str]], *, to_float: bool) -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "sqlite":
        # SQLite keeps numeric affinity dynamically; keep migration as no-op for local dev DBs.
        return

    target_type: sa.types.TypeEngine = sa.Float() if to_float else sa.Integer()
    for table_name, column_name in columns:
        kwargs: dict[str, object] = {
            "existing_type": sa.Integer() if to_float else sa.Float(),
            "type_": target_type,
        }
        if dialect == "postgresql":
            kwargs["postgresql_using"] = f"{column_name}::{'double precision' if to_float else 'integer'}"
        op.alter_column(table_name, column_name, **kwargs)


def upgrade() -> None:
    _alter_columns(
        [
            ("users", "token_balance"),
            ("token_pool", "balance"),
            ("token_ledger", "delta"),
            ("token_ledger", "balance_after"),
            ("token_pool_ledger", "delta"),
            ("token_pool_ledger", "balance_after"),
            ("mailbox_messages", "related_token_delta"),
        ],
        to_float=True,
    )


def downgrade() -> None:
    _alter_columns(
        [
            ("mailbox_messages", "related_token_delta"),
            ("token_pool_ledger", "balance_after"),
            ("token_pool_ledger", "delta"),
            ("token_ledger", "balance_after"),
            ("token_ledger", "delta"),
            ("token_pool", "balance"),
            ("users", "token_balance"),
        ],
        to_float=False,
    )
