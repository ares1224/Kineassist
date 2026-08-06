"""source provenance, evidence hierarchy, retractions, citation records

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-06

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_NEW_DOCUMENT_STATUS_VALUES = [
    "discovered",
    "metadata_pending",
    "downloaded",
    "parsed",
    "quality_check",
    "clinical_review",
    "indexed",
    "rejected",
    "duplicate",
    "retracted",
    "unverifiable",
    "licence_blocked",
    "parsing_failed",
    "outdated",
]


def upgrade() -> None:
    # --- Extension de l'énumération de statut documentaire (section 11) ---
    for value in _NEW_DOCUMENT_STATUS_VALUES:
        op.execute(f"ALTER TYPE document_status ADD VALUE IF NOT EXISTS '{value}'")

    # --- Nouveaux types énumérés ---
    source_priority_level = postgresql.ENUM(
        "a_institutional",
        "b_evidence_synthesis",
        "c_physiotherapy_specialized",
        "d_individual_study",
        "e_consensus_expert",
        "unknown",
        name="source_priority_level",
        create_type=False,
    )
    source_priority_level.create(op.get_bind(), checkfirst=True)

    source_category = postgresql.ENUM(
        "institutional",
        "evidence_synthesis",
        "physiotherapy_specialized",
        "individual_study",
        "consensus_expert",
        "other",
        name="source_category",
        create_type=False,
    )
    source_category.create(op.get_bind(), checkfirst=True)

    origin_source = postgresql.ENUM(
        "manual_upload",
        "pubmed",
        "pedro",
        "cochrane",
        "crossref",
        "institutional_url",
        "other",
        name="origin_source",
        create_type=False,
    )
    origin_source.create(op.get_bind(), checkfirst=True)

    acquisition_method = postgresql.ENUM(
        "manual_upload",
        "api_fetch",
        "admin_url_import",
        name="acquisition_method",
        create_type=False,
    )
    acquisition_method.create(op.get_bind(), checkfirst=True)

    # --- Nouveaux champs sur knowledge_documents ---
    op.add_column("knowledge_documents", sa.Column("doi", sa.String(255), nullable=True))
    op.add_column("knowledge_documents", sa.Column("pmid", sa.String(32), nullable=True))
    op.add_column("knowledge_documents", sa.Column("pedro_id", sa.String(32), nullable=True))
    op.add_column("knowledge_documents", sa.Column("issn", sa.String(20), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "source_priority", source_priority_level, nullable=False, server_default="unknown"
        ),
    )
    op.add_column("knowledge_documents", sa.Column("publication_type", sa.String(120), nullable=True))
    op.add_column("knowledge_documents", sa.Column("study_design", sa.String(120), nullable=True))
    op.add_column("knowledge_documents", sa.Column("sample_size", sa.Integer, nullable=True))
    op.add_column("knowledge_documents", sa.Column("intervention", sa.String(512), nullable=True))
    op.add_column("knowledge_documents", sa.Column("comparator", sa.String(512), nullable=True))
    op.add_column("knowledge_documents", sa.Column("outcomes", sa.Text, nullable=True))
    op.add_column("knowledge_documents", sa.Column("follow_up", sa.String(120), nullable=True))
    op.add_column("knowledge_documents", sa.Column("risk_of_bias", sa.String(120), nullable=True))
    op.add_column(
        "knowledge_documents", sa.Column("certainty_of_evidence", sa.String(120), nullable=True)
    )
    op.add_column(
        "knowledge_documents", sa.Column("clinical_applicability", sa.Text, nullable=True)
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("is_retracted", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "knowledge_documents", sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("knowledge_documents", sa.Column("next_review_at", sa.Date, nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("update_available", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "superseded_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.create_index("ix_knowledge_documents_doi", "knowledge_documents", ["doi"])
    op.create_index("ix_knowledge_documents_pmid", "knowledge_documents", ["pmid"])
    op.create_index("ix_knowledge_documents_pedro_id", "knowledge_documents", ["pedro_id"])
    op.create_index("ix_knowledge_documents_is_retracted", "knowledge_documents", ["is_retracted"])
    op.create_index("ix_knowledge_documents_is_active", "knowledge_documents", ["is_active"])

    # --- trusted_source_domains ---
    op.create_table(
        "trusted_source_domains",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False, unique=True),
        sa.Column("organization_name", sa.String(255), nullable=False),
        sa.Column("source_category", source_category, nullable=False, server_default="other"),
        sa.Column(
            "trust_level", source_priority_level, nullable=False, server_default="unknown"
        ),
        sa.Column("country", sa.String(120), nullable=True),
        sa.Column("specialties", postgresql.ARRAY(sa.String), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("requires_manual_review", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_trusted_source_domains_domain", "trusted_source_domains", ["domain"])

    # --- source_provenance ---
    op.create_table(
        "source_provenance",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("origin_source", origin_source, nullable=False, server_default="manual_upload"),
        sa.Column("origin_url", sa.String(1024), nullable=True),
        sa.Column("canonical_url", sa.String(1024), nullable=True),
        sa.Column("domain", sa.String(255), nullable=True),
        sa.Column(
            "acquisition_method", acquisition_method, nullable=False, server_default="manual_upload"
        ),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "validated_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "confidence_level", source_priority_level, nullable=False, server_default="unknown"
        ),
        sa.Column("admin_notes", sa.Text, nullable=True),
    )

    # --- document_retractions ---
    op.create_table(
        "document_retractions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_of_detection", sa.String(120), nullable=False),
        sa.Column("retraction_notice_url", sa.String(1024), nullable=True),
        sa.Column("reason", sa.Text, nullable=True),
    )
    op.create_index(
        "ix_document_retractions_document_id", "document_retractions", ["document_id"]
    )

    # --- claim_verifications ---
    op.create_table(
        "claim_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total_claims", sa.Integer, nullable=False, server_default="0"),
        sa.Column("supported_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("partially_supported_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("unsupported_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("contradicted_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("citation_missing_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("non_clinical_count", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_claim_verifications_message_id", "claim_verifications", ["message_id"])

    # --- citation_records ---
    op.create_table(
        "citation_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_chunks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("citation_ref", sa.Integer, nullable=False),
        sa.Column("document_version_label", sa.String(50), nullable=True),
    )
    op.create_index("ix_citation_records_message_id", "citation_records", ["message_id"])
    op.create_index("ix_citation_records_document_id", "citation_records", ["document_id"])


def downgrade() -> None:
    op.drop_table("citation_records")
    op.drop_table("claim_verifications")
    op.drop_table("document_retractions")
    op.drop_table("source_provenance")
    op.drop_table("trusted_source_domains")

    op.drop_index("ix_knowledge_documents_is_active", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_is_retracted", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_pedro_id", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_pmid", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_doi", table_name="knowledge_documents")

    for col in (
        "superseded_by_id",
        "update_available",
        "next_review_at",
        "last_checked_at",
        "is_active",
        "is_retracted",
        "clinical_applicability",
        "certainty_of_evidence",
        "risk_of_bias",
        "follow_up",
        "outcomes",
        "comparator",
        "intervention",
        "sample_size",
        "study_design",
        "publication_type",
        "source_priority",
        "issn",
        "pedro_id",
        "pmid",
        "doi",
    ):
        op.drop_column("knowledge_documents", col)

    # NB: PostgreSQL ne permet pas de retirer des valeurs d'un type ENUM
    # existant sans le recréer entièrement ; le downgrade ne retire donc pas
    # les valeurs ajoutées à `document_status` (comportement volontaire,
    # sans impact fonctionnel : elles restent simplement inutilisées).
    postgresql.ENUM(name="acquisition_method").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="origin_source").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="source_category").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="source_priority_level").drop(op.get_bind(), checkfirst=True)
