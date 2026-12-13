"""user ip tracking

Revision ID: 0017_user_ips
Revises: 0016_support_chat
"""
from alembic import op
import sqlalchemy as sa

revision = "0017_user_ips"
down_revision = "0016_support_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("registration_ip", sa.String(45), nullable=True))
    op.add_column("users", sa.Column("last_seen_ip", sa.String(45), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_seen_ip")
    op.drop_column("users", "registration_ip")
