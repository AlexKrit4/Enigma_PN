"""personal bonus links

Revision ID: 0018_site_bonuses
Revises: 0017_user_ips
"""
from alembic import op

revision = "0018_site_bonuses"
down_revision = "0017_user_ips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS site_bonuses ("
        "id uuid PRIMARY KEY, "
        "code varchar(32) UNIQUE NOT NULL, "
        "user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
        "days int NOT NULL, "
        "created_by uuid, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        "redeemed_at timestamptz)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS site_bonuses")
