"""users.is_blocked + vpn_ips

Revision ID: 0019_blocked_vpn_ips
Revises: 0018_site_bonuses
"""
from alembic import op

revision = "0019_blocked_vpn_ips"
down_revision = "0018_site_bonuses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_blocked boolean NOT NULL DEFAULT false")
    op.execute(
        "CREATE TABLE IF NOT EXISTS vpn_ips ("
        "marzban_username text NOT NULL, "
        "ip inet NOT NULL, "
        "first_seen timestamptz NOT NULL DEFAULT now(), "
        "last_seen timestamptz NOT NULL DEFAULT now(), "
        "hits integer NOT NULL DEFAULT 1, "
        "PRIMARY KEY (marzban_username, ip))"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS vpn_ips")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS is_blocked")
