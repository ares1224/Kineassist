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
    DITA = "dita"
    COCHRANE = "cochrane"
    CROSSREF = "crossref"
    PUBLISHER = "publisher"
    INSTITUTIONAL_URL = "institutional_url"
    # Provenance d'une valeur de métadonnée individuelle (section 2 du
    # cahier des charges « provenance ») plutôt que d'un document entier —
    # utilisées uniquement sur `DocumentMetadataProvenance.source_provider`,
    # jamais sur `SourceProvenance.origin_source` (provenance du document).
    PDF_EXTRACTION = "pdf_extraction"
    LLM_EXTRACTION = "llm_extraction"
    LEGACY_UNKNOWN = "legacy_unknown"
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


class MetadataVerificationMethod(str, enum.Enum):
    API_LOOKUP = "api_lookup"  # ex. requête Crossref/NCBI directe sur l'identifiant
    LLM_ASSISTED = "llm_assisted"  # extraction assistée par LLM — jamais source primaire (section 2)
    MANUAL = "manual"  # saisie/vérification humaine (admin)
    UNKNOWN = "unknown"  # valeur historique dont la méthode n'a pas été enregistrée


class MetadataConfidence(str, enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class DocumentMetadataProvenance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance champ par champ d'une métadonnée bibliographique (section 1
    du cahier des charges « provenance / versioning / chunks »).

    Distinct de `SourceProvenance` (une ligne par document, *comment* le
    document a été acquis) : ici, une ligne par (document, champ, source) —
    permet de savoir précisément d'où vient CHAQUE valeur (DOI, PMID,
    licence...), de conserver les valeurs concurrentes en cas de désaccord
    entre fournisseurs plutôt que d'écraser silencieusement, et de
    distinguer une valeur vérifiée par API d'une valeur simplement assistée
    par LLM (jamais considérée comme source de vérité primaire).

    Au plus une ligne `is_primary=True` par (document_id, field_name) —
    contrainte d'unicité partielle posée en migration (Postgres ne permet
    pas d'exprimer "au plus un" avec une UniqueConstraint classique sur une
    colonne booléenne partagée par plusieurs lignes).
    """

    __tablename__ = "document_metadata_provenance"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "field_name", "source_provider", "field_value",
            name="uq_metadata_provenance_no_redundant_row",
        ),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Réservé pour une éventuelle table `document_versions` distincte à
    # l'avenir — le versioning des guidelines actuel vit directement sur
    # `KnowledgeDocument` (`supersedes_document_id`/`superseded_by_id`,
    # section 6), donc toujours NULL aujourd'hui : ne pas y lire de sens.
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    field_name: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    field_value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    source_provider: Mapped[OriginSource] = mapped_column(pg_enum(OriginSource, "origin_source"), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    external_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_method: Mapped[MetadataVerificationMethod] = mapped_column(
        pg_enum(MetadataVerificationMethod, "metadata_verification_method"),
        default=MetadataVerificationMethod.UNKNOWN,
    )
    confidence_level: Mapped[MetadataConfidence | None] = mapped_column(
        pg_enum(MetadataConfidence, "metadata_confidence"), nullable=True
    )
    # Valeur active/canonique pour ce champ à ce jour (section 3 : en cas de
    # désaccord entre fournisseurs, les deux lignes sont conservées, une
    # seule est `is_primary`). Ne signifie pas "vrai" au sens absolu — signifie
    # "retenue selon la hiérarchie de priorité des sources", voir
    # `app.services.metadata_provenance`.
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship()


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
