"""Anti-fraud: registration whitelist and block reason fields.

Revision ID: 0021_antifraud
Revises: 0020_vip
"""

from alembic import op

revision = "0021_antifraud"
down_revision = "0020_vip"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS registration_whitelist ("
        "id uuid PRIMARY KEY, "
        "email varchar(255) NOT NULL UNIQUE, "
        "note varchar(255), "
        "created_at timestamptz NOT NULL DEFAULT now())"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_registration_whitelist_email ON registration_whitelist (email)")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS block_reason varchar(64)")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS blocked_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS blocked_at")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS block_reason")
    op.execute("DROP TABLE IF EXISTS registration_whitelist")
