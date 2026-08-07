"""widen publication_type column (real PubMed records can list many types)

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-06

"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "knowledge_documents", "publication_type",
        existing_type=sa.String(120), type_=sa.String(512), existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "knowledge_documents", "publication_type",
        existing_type=sa.String(512), type_=sa.String(120), existing_nullable=True,
    )
