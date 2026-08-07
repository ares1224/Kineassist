"""add derivable vestibular classification fields (section 21)

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-07

"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_documents", sa.Column("vestibular_category", sa.String(60), nullable=True))
    op.add_column("knowledge_documents", sa.Column("peripheral_or_central", sa.String(20), nullable=True))
    op.add_column("knowledge_documents", sa.Column("affected_canal", sa.String(20), nullable=True))
    op.add_column("knowledge_documents", sa.Column("bppv_mechanism", sa.String(30), nullable=True))
    op.add_column("knowledge_documents", sa.Column("red_flag_category", sa.String(120), nullable=True))


def downgrade() -> None:
    for col in (
        "red_flag_category",
        "bppv_mechanism",
        "affected_canal",
        "peripheral_or_central",
        "vestibular_category",
    ):
        op.drop_column("knowledge_documents", col)
