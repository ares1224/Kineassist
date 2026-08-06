import enum
import uuid

from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enum_utils import pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class SafetyCategory(str, enum.Enum):
    NEURO_URGENCE = "urgence_neurologique"
    CAUDA_EQUINA = "syndrome_queue_de_cheval"
    CARDIOVASCULAIRE = "evenement_cardiovasculaire"
    RESPIRATOIRE = "evenement_respiratoire"
    THROMBOSE = "thrombose_embolie"
    INFECTION = "infection"
    FRACTURE = "fracture"
    CANCER = "cancer_suspecte"
    TRAUMA_GRAVE = "traumatisme_grave"
    DEFICIT_PROGRESSIF = "deficit_neurologique_progressif"
    ETAT_GENERAL = "alteration_etat_general"
    PEDIATRIE = "pediatrie_preoccupante"
    POSTOP = "complication_postoperatoire"
    SUICIDE = "risque_suicidaire"


class RetrievalEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Métriques techniques uniquement — jamais de texte clinique (section 6/21)."""

    __tablename__ = "retrieval_events"

    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    chunks_retrieved: Mapped[int] = mapped_column(Integer, default=0)
    chunks_used: Mapped[int] = mapped_column(Integer, default=0)
    top_lexical_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    top_vector_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    top_rerank_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    abstained: Mapped[bool] = mapped_column(default=False)
    documentation_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    specialty_detected: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(30), default="v1")
    knowledge_base_version: Mapped[str] = mapped_column(String(30), default="v1")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SafetyEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Catégorie et métriques seulement — jamais le texte clinique (section 6/13)."""

    __tablename__ = "safety_events"

    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    category: Mapped[SafetyCategory] = mapped_column(pg_enum(SafetyCategory, "safety_category"))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    triggered_rules: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    action_taken: Mapped[str] = mapped_column(String(60), default="priority_safety_response")


class FeedbackEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "feedback"

    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    rating: Mapped[str] = mapped_column(String(20))  # "positive" | "negative"
    reason_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(1000), nullable=True)
