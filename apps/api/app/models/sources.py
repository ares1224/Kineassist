"""Provenance, confiance documentaire et traçabilité des citations.

Complète `app.models.knowledge` (métadonnées bibliographiques/cliniques du
document) avec : la liste blanche de domaines de confiance, le registre
d'acquisition/vérification par document, les rétractations détectées, et
des métriques agrégées (jamais de texte clinique — voir la même politique
que `retrieval_events`/`safety_events`) sur la vérification des
affirmations et les citations effectivement utilisées.
"""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enum_utils import pg_enum
from app.models.knowledge import SourcePriorityLevel
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class SourceCategory(str, enum.Enum):
    INSTITUTIONAL = "institutional"
    EVIDENCE_SYNTHESIS = "evidence_synthesis"
    PHYSIOTHERAPY_SPECIALIZED = "physiotherapy_specialized"
    INDIVIDUAL_STUDY = "individual_study"
    CONSENSUS_EXPERT = "consensus_expert"
    OTHER = "other"


class TrustedSourceDomain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Liste blanche de domaines autorisés pour l'acquisition documentaire
    (section 9). Un domaine autorisé ne rend pas un document fiable pour
    autant : chaque document reste individuellement validé.
    """

    __tablename__ = "trusted_source_domains"

    domain: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_category: Mapped[SourceCategory] = mapped_column(
        pg_enum(SourceCategory, "source_category"), default=SourceCategory.OTHER
    )
    trust_level: Mapped[SourcePriorityLevel] = mapped_column(
        pg_enum(SourcePriorityLevel, "source_priority_level"), default=SourcePriorityLevel.UNKNOWN
    )
    country: Mapped[str | None] = mapped_column(String(120), nullable=True)
    specialties: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OriginSource(str, enum.Enum):
    MANUAL_UPLOAD = "manual_upload"
    PUBMED = "pubmed"
    EUROPE_PMC = "europe_pmc"
    PEDRO = "pedro"
    COCHRANE = "cochrane"
    CROSSREF = "crossref"
    INSTITUTIONAL_URL = "institutional_url"
    OTHER = "other"


class AcquisitionMethod(str, enum.Enum):
    MANUAL_UPLOAD = "manual_upload"
    API_FETCH = "api_fetch"
    ADMIN_URL_IMPORT = "admin_url_import"


class SourceProvenance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registre de provenance (section 10) : une ligne par document, centrée
    sur *comment* et *par qui* le document a été acquis et vérifié — les
    métadonnées bibliographiques/cliniques elles-mêmes vivent sur
    `KnowledgeDocument` pour éviter une double source de vérité.
    """

    __tablename__ = "source_provenance"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    origin_source: Mapped[OriginSource] = mapped_column(
        pg_enum(OriginSource, "origin_source"), default=OriginSource.MANUAL_UPLOAD
    )
    origin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    acquisition_method: Mapped[AcquisitionMethod] = mapped_column(
        pg_enum(AcquisitionMethod, "acquisition_method"), default=AcquisitionMethod.MANUAL_UPLOAD
    )
    acquired_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_verified_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    validated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    validated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confidence_level: Mapped[SourcePriorityLevel] = mapped_column(
        pg_enum(SourcePriorityLevel, "source_priority_level"), default=SourcePriorityLevel.UNKNOWN
    )
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="provenance")


class ExternalReferenceType(str, enum.Enum):
    """Base externe dans laquelle un document est référencé (section 18) —
    un même article indexé simultanément dans PubMed, Europe PMC et PEDro
    doit rester un seul `KnowledgeDocument` avec plusieurs lignes ici,
    jamais trois documents distincts.
    """

    PUBMED = "pubmed"
    EUROPE_PMC = "europe_pmc"
    PEDRO = "pedro"
    DITA = "dita"
    CROSSREF = "crossref"
    INSTITUTIONAL = "institutional"


class ExternalReference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "external_references"
    __table_args__ = (
        UniqueConstraint("source_type", "external_id", name="uq_external_reference_source_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[ExternalReferenceType] = mapped_column(
        pg_enum(ExternalReferenceType, "external_reference_type"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="external_references")


class DocumentRetraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rétractation détectée pour un document (section 12)."""

    __tablename__ = "document_retractions"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    detected_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_of_detection: Mapped[str] = mapped_column(String(120), nullable=False)
    retraction_notice_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClaimVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Métriques agrégées de la passe de vérification des affirmations
    (section 23) pour un message donné — jamais le texte des affirmations
    elles-mêmes, conformément à la politique de minimisation déjà en place
    pour `retrieval_events`/`safety_events` (voir compliance/README.md).
    """

    __tablename__ = "claim_verifications"

    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    total_claims: Mapped[int] = mapped_column(Integer, default=0)
    supported_count: Mapped[int] = mapped_column(Integer, default=0)
    partially_supported_count: Mapped[int] = mapped_column(Integer, default=0)
    unsupported_count: Mapped[int] = mapped_column(Integer, default=0)
    contradicted_count: Mapped[int] = mapped_column(Integer, default=0)
    citation_missing_count: Mapped[int] = mapped_column(Integer, default=0)
    non_clinical_count: Mapped[int] = mapped_column(Integer, default=0)


class CitationRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Trace normalisée des citations effectivement affichées (section 31) —
    permet notamment le tableau de couverture par spécialité (section 28)
    et le suivi des sources les plus/moins utilisées. Ne duplique que des
    identifiants et le numéro affiché, jamais le texte de l'affirmation.
    """

    __tablename__ = "citation_records"

    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), nullable=False
    )
    citation_ref: Mapped[int] = mapped_column(Integer, nullable=False)
    document_version_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
