"""per-user WEB proxy credentials on proxy_access

Revision ID: 0013_proxy_web
Revises: 0012_email_verified
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_proxy_web"
down_revision = "0012_email_verified"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("proxy_access", sa.Column("web_username", sa.String(length=64), nullable=True))
    op.add_column("proxy_access", sa.Column("web_secret", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_proxy_access_web_username", "proxy_access", ["web_username"])


def downgrade() -> None:
    op.drop_constraint("uq_proxy_access_web_username", "proxy_access", type_="unique")
    op.drop_column("proxy_access", "web_secret")
    op.drop_column("proxy_access", "web_username")
