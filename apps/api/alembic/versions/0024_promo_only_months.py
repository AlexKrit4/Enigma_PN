"""Optionally restrict checkout promos to a subscription period.

Revision ID: 0024_promo_only_months
Revises: 0023_period_bonuses
"""

from alembic import op

revision = "0024_promo_only_months"
down_revision = "0023_period_bonuses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE promo_codes "
        "ADD COLUMN IF NOT EXISTS only_months integer"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE promo_codes DROP COLUMN IF EXISTS only_months")
