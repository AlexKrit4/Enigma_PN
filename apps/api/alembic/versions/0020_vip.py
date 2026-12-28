"""VIP ladder: lifetime traffic counters and awarded rank on users.

Revision ID: 0020_vip
Revises: 0019_blocked_vpn_ips
"""

from alembic import op

revision = "0020_vip"
down_revision = "0019_blocked_vpn_ips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS vip_traffic_bytes bigint NOT NULL DEFAULT 0")
    op.execute(
        "CREATE TABLE IF NOT EXISTS vip_counters ("
        "marzban_username text PRIMARY KEY, "
        "last_bytes bigint NOT NULL DEFAULT 0)"
    )
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS vip_rank integer NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS vip_initialized boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS vip_initialized")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS vip_rank")
    op.execute("DROP TABLE IF EXISTS vip_counters")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS vip_traffic_bytes")
