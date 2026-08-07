"""field-level metadata provenance, guideline versioning, chunk cleanup fields

Non-destructive by design (section 25/26 of the "provenance/versioning/chunks"
brief): every new column is nullable or carries a server default matching
current implicit behaviour (is_current=true, is_active=true,
is_retrievable=true) — no backfill is required for the migration itself to
be safe, and the genuinely unknown fields (guideline_family_id,
relation_confidence, content_hash, chunk_quality_score...) are left NULL for
the dedicated backfill scripts to fill in.

Revision ID: 0010
Revises: 0009
Create Date: 2026-08-07

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Nouvelles valeurs de l'enum existant origin_source (réutilisé pour
    # la provenance champ-par-champ plutôt que de créer un enum concurrent).
    for value in ("publisher", "pdf_extraction", "llm_extraction", "legacy_unknown", "dita"):
        op.execute(f"ALTER TYPE origin_source ADD VALUE IF NOT EXISTS '{value}'")

    # --- Nouveaux types enum
    metadata_verification_method = postgresql.ENUM(
        "api_lookup", "llm_assisted", "manual", "unknown",
        name="metadata_verification_method", create_type=False,
    )
    metadata_verification_method.create(op.get_bind(), checkfirst=True)

    metadata_confidence = postgresql.ENUM(
        "high", "medium", "low", "unknown",
        name="metadata_confidence", create_type=False,
    )
    metadata_confidence.create(op.get_bind(), checkfirst=True)

    guideline_relation_confidence = postgresql.ENUM(
        "confirmed", "probable", "manual_review", "rejected",
        name="guideline_relation_confidence", create_type=False,
    )
    guideline_relation_confidence.create(op.get_bind(), checkfirst=True)

    # --- Provenance champ par champ (section 1-3)
    op.create_table(
        "document_metadata_provenance",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("document_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("field_name", sa.String(60), nullable=False),
        sa.Column("field_value", sa.Text(), nullable=False),
        sa.Column("normalized_value", sa.Text(), nullable=True),
        sa.Column(
            "source_provider",
            postgresql.ENUM(
                "manual_upload", "pubmed", "europe_pmc", "pedro", "dita", "cochrane", "crossref",
                "publisher", "institutional_url", "pdf_extraction", "llm_extraction", "legacy_unknown", "other",
                name="origin_source", create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("source_url", sa.String(1024), nullable=True),
        sa.Column("external_identifier", sa.String(255), nullable=True),
        sa.Column("verification_method", metadata_verification_method, nullable=False, server_default="unknown"),
        sa.Column("confidence_level", metadata_confidence, nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "document_id", "field_name", "source_provider", "field_value",
            name="uq_metadata_provenance_no_redundant_row",
        ),
    )
    op.create_index(
        "ix_document_metadata_provenance_document_id", "document_metadata_provenance", ["document_id"]
    )
    op.create_index(
        "ix_document_metadata_provenance_field_name", "document_metadata_provenance", ["field_name"]
    )
    # Au plus une ligne "is_primary" par (document_id, field_name) — une
    # UniqueConstraint classique ne peut pas exprimer cette contrainte
    # partielle (elle porterait sur toutes les lignes, y compris
    # is_primary=false) ; un index unique partiel le peut.
    op.create_index(
        "uq_metadata_provenance_one_primary_per_field",
        "document_metadata_provenance",
        ["document_id", "field_name"],
        unique=True,
        postgresql_where=sa.text("is_primary = true"),
    )

    # --- Versioning des guidelines (section 5-10) — vient compléter les
    # colonnes existantes supersedes_document_id/superseded_by_id.
    op.add_column("knowledge_documents", sa.Column("guideline_family_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("relation_confidence", guideline_relation_confidence, nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("relation_evidence", postgresql.ARRAY(sa.String()), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("guideline_relation_review_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_knowledge_documents_guideline_family_id", "knowledge_documents", ["guideline_family_id"])

    # --- Nettoyage/dédoublonnage chunk-level (section 13-20)
    op.add_column("knowledge_chunks", sa.Column("content_hash", sa.String(64), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("normalized_content_hash", sa.String(64), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("chunk_quality_score", sa.Float(), nullable=True))
    op.add_column(
        "knowledge_chunks", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.add_column(
        "knowledge_chunks", sa.Column("is_retrievable", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.create_index("ix_knowledge_chunks_content_hash", "knowledge_chunks", ["content_hash"])
    op.create_index("ix_knowledge_chunks_normalized_content_hash", "knowledge_chunks", ["normalized_content_hash"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_chunks_normalized_content_hash", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_content_hash", table_name="knowledge_chunks")
    op.drop_column("knowledge_chunks", "is_retrievable")
    op.drop_column("knowledge_chunks", "is_active")
    op.drop_column("knowledge_chunks", "chunk_quality_score")
    op.drop_column("knowledge_chunks", "normalized_content_hash")
    op.drop_column("knowledge_chunks", "content_hash")

    op.drop_index("ix_knowledge_documents_guideline_family_id", table_name="knowledge_documents")
    op.drop_column("knowledge_documents", "guideline_relation_review_required")
    op.drop_column("knowledge_documents", "relation_evidence")
    op.drop_column("knowledge_documents", "relation_confidence")
    op.drop_column("knowledge_documents", "is_current")
    op.drop_column("knowledge_documents", "guideline_family_id")

    op.drop_index("uq_metadata_provenance_one_primary_per_field", table_name="document_metadata_provenance")
    op.drop_index("ix_document_metadata_provenance_field_name", table_name="document_metadata_provenance")
    op.drop_index("ix_document_metadata_provenance_document_id", table_name="document_metadata_provenance")
    op.drop_table("document_metadata_provenance")

    postgresql.ENUM(name="guideline_relation_confidence").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="metadata_confidence").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="metadata_verification_method").drop(op.get_bind(), checkfirst=True)
    # Les valeurs ajoutées à origin_source ne sont pas retirées au downgrade
    # (PostgreSQL ne permet pas de retirer une valeur d'un type ENUM sans
    # recréer le type entier) — les valeurs restent inertes si inutilisées.
