"""add pedro_score column (section 9 : jamais recalculé par le LLM)

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-06

"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_documents", sa.Column("pedro_score", sa.Integer, nullable=True))


def downgrade() -> None:
    op.drop_column("knowledge_documents", "pedro_score")
