"""add message status (pending/generating/completed/failed)

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-07

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    message_status = postgresql.ENUM(
        "pending", "generating", "completed", "failed",
        name="message_status",
        create_type=False,
    )
    message_status.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "messages",
        sa.Column("status", message_status, nullable=False, server_default="completed"),
    )


def downgrade() -> None:
    op.drop_column("messages", "status")
    postgresql.ENUM(name="message_status").drop(op.get_bind(), checkfirst=True)
