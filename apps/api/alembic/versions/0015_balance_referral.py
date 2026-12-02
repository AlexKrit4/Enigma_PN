"""internal balance ledger + 6-letter referral codes

Revision ID: 0015_balance_referral
Revises: 0014_device_extras_promos
"""

from __future__ import annotations

import secrets

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015_balance_referral"
down_revision = "0014_device_extras_promos"
branch_labels = None
depends_on = None

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def _new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(6))


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "balance", sa.Numeric(10, 2), nullable=False, server_default="0"
        ),
    )
    op.create_table(
        "balance_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("delta", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id"),
            nullable=True,
        ),
        sa.Column(
            "source_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_balance_tx_user_created",
        "balance_transactions",
        ["user_id", "created_at"],
    )
    op.create_index(
        op.f("ix_balance_transactions_user_id"),
        "balance_transactions",
        ["user_id"],
    )

    # Normalize legacy referral codes to the new 6-letter format.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id FROM users")).fetchall()
    used: set[str] = set()
    for (uid,) in rows:
        code = _new_code()
        while code in used:
            code = _new_code()
        used.add(code)
        conn.execute(
            sa.text("UPDATE users SET referral_code = :code WHERE id = :uid"),
            {"code": code, "uid": uid},
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_balance_transactions_user_id"), table_name="balance_transactions")
    op.drop_index("ix_balance_tx_user_created", table_name="balance_transactions")
    op.drop_table("balance_transactions")
    op.drop_column("users", "balance")
