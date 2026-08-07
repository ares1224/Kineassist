"""knowledge base acquisition: taxonomy fields, external references, acquisition runs

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-06

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Taxonomie et classification sur knowledge_documents ---
    op.add_column("knowledge_documents", sa.Column("pmcid", sa.String(32), nullable=True))
    op.add_column("knowledge_documents", sa.Column("dita_id", sa.String(32), nullable=True))
    op.add_column("knowledge_documents", sa.Column("original_title", sa.String(512), nullable=True))
    op.add_column("knowledge_documents", sa.Column("subspecialty", sa.String(120), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("vestibular_priority", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "knowledge_documents", sa.Column("mesh_terms", postgresql.ARRAY(sa.String), nullable=True)
    )
    op.add_column(
        "knowledge_documents", sa.Column("keywords", postgresql.ARRAY(sa.String), nullable=True)
    )
    op.add_column("knowledge_documents", sa.Column("discovery_source", sa.String(120), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("full_text_available", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("open_access", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("knowledge_documents", sa.Column("licence", sa.String(255), nullable=True))
    op.add_column("knowledge_documents", sa.Column("copyright_status", sa.String(255), nullable=True))

    op.create_index("ix_knowledge_documents_pmcid", "knowledge_documents", ["pmcid"])
    op.create_index("ix_knowledge_documents_dita_id", "knowledge_documents", ["dita_id"])
    op.create_index("ix_knowledge_documents_subspecialty", "knowledge_documents", ["subspecialty"])
    op.create_index(
        "ix_knowledge_documents_vestibular_priority", "knowledge_documents", ["vestibular_priority"]
    )

    # --- external_references (section 18 : dédoublonnage multi-sources) ---
    external_reference_type = postgresql.ENUM(
        "pubmed", "europe_pmc", "pedro", "dita", "crossref", "institutional",
        name="external_reference_type",
        create_type=False,
    )
    external_reference_type.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "external_references",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", external_reference_type, nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("url", sa.String(1024), nullable=True),
        sa.UniqueConstraint("source_type", "external_id", name="uq_external_reference_source_id"),
    )
    op.create_index("ix_external_references_document_id", "external_references", ["document_id"])

    # --- acquisition_runs (section 28 : reprise après interruption) ---
    acquisition_run_status = postgresql.ENUM(
        "running", "completed", "interrupted", "failed",
        name="acquisition_run_status",
        create_type=False,
    )
    acquisition_run_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "acquisition_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("specialty", sa.String(60), nullable=False),
        sa.Column("query_id", sa.String(120), nullable=False),
        sa.Column("source", sa.String(60), nullable=False),
        sa.Column("status", acquisition_run_status, nullable=False, server_default="running"),
        sa.Column("cursor_offset", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_external_id", sa.String(120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("candidates_created", sa.Integer, nullable=False, server_default="0"),
        sa.Column("duplicates_found", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rejected_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text, nullable=True),
    )
    op.create_index("ix_acquisition_runs_specialty", "acquisition_runs", ["specialty"])
    op.create_index("ix_acquisition_runs_query_id", "acquisition_runs", ["query_id"])


def downgrade() -> None:
    op.drop_table("acquisition_runs")
    postgresql.ENUM(name="acquisition_run_status").drop(op.get_bind(), checkfirst=True)

    op.drop_table("external_references")
    postgresql.ENUM(name="external_reference_type").drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_knowledge_documents_vestibular_priority", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_subspecialty", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_dita_id", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_pmcid", table_name="knowledge_documents")

    for col in (
        "copyright_status",
        "licence",
        "open_access",
        "full_text_available",
        "discovery_source",
        "keywords",
        "mesh_terms",
        "vestibular_priority",
        "subspecialty",
        "original_title",
        "dita_id",
        "pmcid",
    ):
        op.drop_column("knowledge_documents", col)
