"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-08-06

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

EMBEDDING_DIM = 384


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    user_role = postgresql.ENUM("kine", "admin", name="user_role", create_type=False)
    user_role.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="kine"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("is_approved", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("rpps_number", sa.String(32), nullable=True),
        sa.Column("rpps_verified", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False, server_default="Nouvelle conversation"),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])

    message_role = postgresql.ENUM(
        "user", "assistant", "system", name="message_role", create_type=False
    )
    message_role.create(op.get_bind(), checkfirst=True)
    documentation_level = postgresql.ENUM(
        "solid",
        "partial",
        "insufficient",
        "contradictory",
        name="documentation_level",
        create_type=False,
    )
    documentation_level.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", message_role, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("anonymization_applied", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("anonymization_categories", postgresql.JSON, nullable=True),
        sa.Column("documentation_level", documentation_level, nullable=True),
        sa.Column("citations", postgresql.JSON, nullable=True),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])

    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("organization_type", sa.String(120), nullable=True),
        sa.Column("country_or_jurisdiction", sa.String(120), nullable=True),
        sa.Column("website", sa.String(512), nullable=True),
    )

    document_status = postgresql.ENUM(
        "draft", "validated", "archived", name="document_status", create_type=False
    )
    document_status.create(op.get_bind(), checkfirst=True)
    evidence_level = postgresql.ENUM(
        "high",
        "moderate",
        "low",
        "expert_opinion",
        "unknown",
        name="evidence_level",
        create_type=False,
    )
    evidence_level.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "knowledge_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("author", sa.String(255), nullable=True),
        sa.Column("specialty", sa.String(120), nullable=False),
        sa.Column("anatomical_region", sa.String(120), nullable=True),
        sa.Column("population", sa.String(120), nullable=True),
        sa.Column("pathology", sa.String(255), nullable=True),
        sa.Column("document_type", sa.String(120), nullable=True),
        sa.Column("evidence_level", evidence_level, nullable=False, server_default="unknown"),
        sa.Column("publication_date", sa.Date, nullable=True),
        sa.Column("last_reviewed_date", sa.Date, nullable=True),
        sa.Column("version_label", sa.String(50), nullable=True),
        sa.Column("language", sa.String(10), nullable=False, server_default="fr"),
        sa.Column("territory", sa.String(120), nullable=True),
        sa.Column("official_url", sa.String(1024), nullable=True),
        sa.Column("license_note", sa.String(512), nullable=True),
        sa.Column("checksum", sa.String(128), nullable=False),
        sa.Column("status", document_status, nullable=False, server_default="draft"),
        sa.Column(
            "validated_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "supersedes_document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("extraction_warning", sa.Text, nullable=True),
        sa.Column("raw_storage_path", sa.String(1024), nullable=True),
    )
    op.create_index("ix_knowledge_documents_specialty", "knowledge_documents", ["specialty"])
    op.create_index("ix_knowledge_documents_status", "knowledge_documents", ["status"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("section_title", sa.String(512), nullable=True),
        sa.Column("parent_section_title", sa.String(512), nullable=True),
        sa.Column("page_number", sa.Integer, nullable=True),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("token_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True),
        sa.Column("clinical_tags", postgresql.ARRAY(sa.String), nullable=True),
    )
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_content_trgm ON knowledge_chunks "
        "USING gin (content gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_ivfflat ON knowledge_chunks "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )

    safety_category = postgresql.ENUM(
        "urgence_neurologique",
        "syndrome_queue_de_cheval",
        "evenement_cardiovasculaire",
        "evenement_respiratoire",
        "thrombose_embolie",
        "infection",
        "fracture",
        "cancer_suspecte",
        "traumatisme_grave",
        "deficit_neurologique_progressif",
        "alteration_etat_general",
        "pediatrie_preoccupante",
        "complication_postoperatoire",
        "risque_suicidaire",
        name="safety_category",
        create_type=False,
    )
    safety_category.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "retrieval_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("chunks_retrieved", sa.Integer, nullable=False, server_default="0"),
        sa.Column("chunks_used", sa.Integer, nullable=False, server_default="0"),
        sa.Column("top_lexical_score", sa.Float, nullable=True),
        sa.Column("top_vector_score", sa.Float, nullable=True),
        sa.Column("top_rerank_score", sa.Float, nullable=True),
        sa.Column("abstained", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("documentation_level", sa.String(30), nullable=True),
        sa.Column("specialty_detected", sa.String(120), nullable=True),
        sa.Column("prompt_version", sa.String(30), nullable=False, server_default="v1"),
        sa.Column("knowledge_base_version", sa.String(30), nullable=False, server_default="v1"),
        sa.Column("latency_ms", sa.Integer, nullable=True),
    )

    op.create_table(
        "safety_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", safety_category, nullable=False),
        sa.Column("confidence", sa.Float, nullable=False, server_default="0"),
        sa.Column("triggered_rules", postgresql.JSON, nullable=True),
        sa.Column(
            "action_taken", sa.String(60), nullable=False, server_default="priority_safety_response"
        ),
    )

    op.create_table(
        "feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rating", sa.String(20), nullable=False),
        sa.Column("reason_category", sa.String(60), nullable=True),
        sa.Column("comment", sa.String(1000), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("feedback")
    op.drop_table("safety_events")
    op.drop_table("retrieval_events")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")
    op.drop_table("knowledge_sources")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("users")

    for enum_name in (
        "safety_category",
        "evidence_level",
        "document_status",
        "documentation_level",
        "message_role",
        "user_role",
    ):
        postgresql.ENUM(name=enum_name).drop(op.get_bind(), checkfirst=True)
