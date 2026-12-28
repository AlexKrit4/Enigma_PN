"""temporary extra device slots + checkout promo kinds

Revision ID: 0014_device_extras_promos
Revises: 0013_proxy_web
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_device_extras_promos"
down_revision = "0013_proxy_web"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("extra_devices", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "subscriptions",
        sa.Column("extra_devices_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "promo_codes",
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="grant"),
    )
    op.add_column("promo_codes", sa.Column("percent", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("promo_codes", "percent")
    op.drop_column("promo_codes", "kind")
    op.drop_column("subscriptions", "extra_devices_until")
    op.drop_column("subscriptions", "extra_devices")
