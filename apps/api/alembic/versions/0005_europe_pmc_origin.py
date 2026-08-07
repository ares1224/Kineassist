"""add europe_pmc value to origin_source enum

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-06

"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE origin_source ADD VALUE IF NOT EXISTS 'europe_pmc'")


def downgrade() -> None:
    # PostgreSQL ne permet pas de retirer une valeur d'un type ENUM sans le
    # recréer entièrement (même limitation que documentée dans 0002) : la
    # valeur reste simplement inutilisée après un downgrade.
    pass
