import enum
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.db.base import Base
from app.models.enum_utils import pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

settings = get_settings()


class DocumentStatus(str, enum.Enum):
    """Cycle de vie d'un document (section 11 du cahier des charges RAG).

    `draft`/`validated`/`archived` restent le flux simple de l'import manuel
    admin (inchangé). Les valeurs supplémentaires couvrent le pipeline de
    découverte automatisée (PubMed, etc., voir app/sources/) : un candidat
    transite par les étapes intermédiaires avant d'atteindre `validated`.
    Seuls `validated` et `indexed` rendent un document éligible à la
    génération (voir app.rag.retrieval).
    """

    DISCOVERED = "discovered"
    METADATA_PENDING = "metadata_pending"
    DOWNLOADED = "downloaded"
    PARSED = "parsed"
    QUALITY_CHECK = "quality_check"
    CLINICAL_REVIEW = "clinical_review"
    DRAFT = "draft"
    VALIDATED = "validated"
    INDEXED = "indexed"
    REJECTED = "rejected"
    DUPLICATE = "duplicate"
    RETRACTED = "retracted"
    UNVERIFIABLE = "unverifiable"
    LICENCE_BLOCKED = "licence_blocked"
    PARSING_FAILED = "parsing_failed"
    OUTDATED = "outdated"
    ARCHIVED = "archived"


USABLE_IN_RETRIEVAL_STATUSES = (DocumentStatus.VALIDATED, DocumentStatus.INDEXED)


class EvidenceLevel(str, enum.Enum):
    HIGH = "high"  # ex: revues systématiques, RCT de forte puissance
    MODERATE = "moderate"
    LOW = "low"
    EXPERT_OPINION = "expert_opinion"
    UNKNOWN = "unknown"


class SourcePriorityLevel(str, enum.Enum):
    """Hiérarchie des sources (section 2) — indépendante de `EvidenceLevel`
    (force méthodologique) : décrit plutôt le *type* de source.
    """

    A_INSTITUTIONAL = "a_institutional"  # HAS, OMS, NICE, ANSM, INCa...
    B_EVIDENCE_SYNTHESIS = "b_evidence_synthesis"  # Cochrane, revues systématiques
    C_PHYSIOTHERAPY_SPECIALIZED = "c_physiotherapy_specialized"  # PEDro, APTA, JOSPT...
    D_INDIVIDUAL_STUDY = "d_individual_study"  # RCT, cohortes, etc.
    E_CONSENSUS_EXPERT = "e_consensus_expert"
    UNKNOWN = "unknown"


class GuidelineRelationConfidence(str, enum.Enum):
    """Confiance dans une relation `supersedes_document_id` détectée
    automatiquement (section 8 du cahier des charges « versioning »).

    Seule `CONFIRMED` autorise un remplacement effectif du retrieval
    clinique par défaut (section 10) ; `PROBABLE`/`MANUAL_REVIEW` restent
    visibles à l'administrateur mais n'excluent pas encore l'ancienne
    version tant qu'elles ne sont pas confirmées manuellement.
    """

    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    MANUAL_REVIEW = "manual_review"
    REJECTED = "rejected"


class KnowledgeSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Organisme éditeur (HAS, OMS, NICE, Cochrane, société savante, etc.)."""

    __tablename__ = "knowledge_sources"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country_or_jurisdiction: Mapped[str | None] = mapped_column(String(120), nullable=True)
    website: Mapped[str | None] = mapped_column(String(512), nullable=True)

    documents: Mapped[list["KnowledgeDocument"]] = relationship(back_populates="source")


class KnowledgeDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_documents"

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="RESTRICT"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    specialty: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    anatomical_region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    population: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pathology: Mapped[str | None] = mapped_column(String(255), nullable=True)
    document_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_level: Mapped[EvidenceLevel] = mapped_column(
        pg_enum(EvidenceLevel, "evidence_level"), default=EvidenceLevel.UNKNOWN
    )
    publication_date: Mapped[Date | None] = mapped_column(Date, nullable=True)
    last_reviewed_date: Mapped[Date | None] = mapped_column(Date, nullable=True)
    version_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="fr")
    territory: Mapped[str | None] = mapped_column(String(120), nullable=True)
    official_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    license_note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)

    # Identifiants bibliographiques (section 3, 5, 6) — permettent la
    # vérification (Crossref/NCBI) et le dédoublonnage.
    doi: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    pmid: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    pmcid: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    pedro_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    pedro_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dita_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    issn: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Taxonomie et classification (base de connaissances, sections 11-14,
    # 17) — jamais attribuées par le LLM (section 22) : voir
    # `app.taxonomy.classify_document`, purement déterministe par mots-clés.
    original_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    subspecialty: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    vestibular_priority: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    mesh_terms: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    keywords: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    discovery_source: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Classification vestibulaire fine (section 21) — dérivée uniquement des
    # termes taxonomiques trouvés (`app.taxonomy.vestibular.derive_vestibular_metadata`),
    # jamais devinée : reste `None` quand non déterminable sans lecture du
    # texte intégral (ex. nystagmus_type, laterality, acute/subacute/chronic
    # ne sont volontairement pas automatisés, voir section 38).
    vestibular_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    peripheral_or_central: Mapped[str | None] = mapped_column(String(20), nullable=True)
    affected_canal: Mapped[str | None] = mapped_column(String(20), nullable=True)
    bppv_mechanism: Mapped[str | None] = mapped_column(String(30), nullable=True)
    red_flag_category: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Droits et disponibilité du texte (section 6/20) — un résumé seul
    # (`full_text_available=False`) ne doit jamais être présenté comme une
    # analyse du texte intégral (voir `app.rag.system_prompt`).
    full_text_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    open_access: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    licence: Mapped[str | None] = mapped_column(String(255), nullable=True)
    copyright_status: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Hiérarchie et métadonnées d'évaluation de la preuve (sections 2, 13).
    source_priority: Mapped[SourcePriorityLevel] = mapped_column(
        pg_enum(SourcePriorityLevel, "source_priority_level"), default=SourcePriorityLevel.UNKNOWN
    )
    publication_type: Mapped[str | None] = mapped_column(String(512), nullable=True)
    study_design: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sample_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intervention: Mapped[str | None] = mapped_column(String(512), nullable=True)
    comparator: Mapped[str | None] = mapped_column(String(512), nullable=True)
    outcomes: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up: Mapped[str | None] = mapped_column(String(120), nullable=True)
    risk_of_bias: Mapped[str | None] = mapped_column(String(120), nullable=True)
    certainty_of_evidence: Mapped[str | None] = mapped_column(String(120), nullable=True)
    clinical_applicability: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Intégrité scientifique (section 12) — un document rétracté ou inactif
    # est exclu de la génération quel que soit son statut par ailleurs.
    is_retracted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    # Suivi des mises à jour (section 27).
    last_checked_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at: Mapped[Date | None] = mapped_column(Date, nullable=True)
    update_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    status: Mapped[DocumentStatus] = mapped_column(
        pg_enum(DocumentStatus, "document_status"), default=DocumentStatus.DRAFT, index=True
    )
    validated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    supersedes_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True
    )
    # Versioning des guidelines (section 5-10 du cahier des charges
    # « versioning ») — vient compléter supersedes_document_id/superseded_by_id
    # ci-dessus plutôt que créer un second système : `guideline_family_id`
    # regroupe toutes les versions d'une même famille (stable une fois
    # attribué, généré à la première relation détectée dans la famille),
    # `is_current` est ce que le RAG clinique filtre par défaut (section 10).
    guideline_family_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    relation_confidence: Mapped[GuidelineRelationConfidence | None] = mapped_column(
        pg_enum(GuidelineRelationConfidence, "guideline_relation_confidence"), nullable=True
    )
    relation_evidence: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    guideline_relation_review_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    extraction_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    source: Mapped["KnowledgeSource"] = relationship(back_populates="documents")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    provenance: Mapped["SourceProvenance"] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    external_references: Mapped[list["ExternalReference"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class KnowledgeChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )

    section_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    parent_section_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0)

    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(settings.embedding_dim), nullable=True
    )

    # tags cliniques dénormalisés pour filtrage rapide (population, région, etc.)
    clinical_tags: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)

    # Nettoyage/dédoublonnage chunk-level (section 13-20 du cahier des
    # charges « chunks »). `content_hash` détecte les doublons exacts,
    # `normalized_content_hash` (espaces/casse normalisés) les quasi-
    # doublons — comparés uniquement AU SEIN d'un même document (section 18 :
    # le dédoublonnage strict ne doit jamais fusionner deux documents
    # scientifiques distincts qui citeraient la même phrase).
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    normalized_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    chunk_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Ne jamais supprimer physiquement un chunk déjà cité historiquement
    # (section 23) : le désactiver (`is_active=False`) et/ou l'exclure du
    # retrieval (`is_retrievable=False`) préserve son identifiant pour les
    # citations existantes tout en l'excluant des nouvelles réponses.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_retrievable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")
