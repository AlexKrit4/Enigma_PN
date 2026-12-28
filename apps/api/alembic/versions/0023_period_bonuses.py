"""Snapshot eligibility for weekly and monthly activity bonuses.

Revision ID: 0023_period_bonuses
Revises: 0022_registration_denials
"""

from alembic import op

revision = "0023_period_bonuses"
down_revision = "0022_registration_denials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS site_period_bonuses ("
        "id uuid PRIMARY KEY, "
        "code varchar(32) UNIQUE NOT NULL, "
        "kind varchar(16) NOT NULL CHECK (kind IN ('weekly', 'monthly')), "
        "period_start timestamptz NOT NULL, "
        "period_end timestamptz NOT NULL, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        "created_by uuid REFERENCES users(id) ON DELETE SET NULL)"
    )
    op.execute(
        "CREATE TABLE IF NOT EXISTS site_period_bonus_grants ("
        "bonus_id uuid NOT NULL REFERENCES site_period_bonuses(id) ON DELETE CASCADE, "
        "user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
        "traffic_bytes bigint NOT NULL, "
        "vip_rank int NOT NULL, "
        "hours int NOT NULL, "
        "redeemed_at timestamptz, "
        "PRIMARY KEY (bonus_id, user_id))"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS site_period_bonus_grants")
    op.execute("DROP TABLE IF EXISTS site_period_bonuses")
