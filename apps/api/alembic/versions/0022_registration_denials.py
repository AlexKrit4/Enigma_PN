"""Store anti-fraud registration denials.

Revision ID: 0022_registration_denials
Revises: 0021_antifraud
"""

from alembic import op

revision = "0022_registration_denials"
down_revision = "0021_antifraud"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS registration_denials ("
        "id uuid PRIMARY KEY, "
        "email varchar(255) NOT NULL, "
        "ip varchar(45), "
        "reason text NOT NULL, "
        "created_at timestamptz NOT NULL DEFAULT now())"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_registration_denials_email ON registration_denials (email)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_registration_denials_created_at ON registration_denials (created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS registration_denials")
