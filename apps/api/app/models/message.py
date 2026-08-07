import enum
import uuid

from sqlalchemy import ForeignKey, JSON, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enum_utils import pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class DocumentationLevel(str, enum.Enum):
    SOLID = "solid"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    CONTRADICTORY = "contradictory"


class MessageStatus(str, enum.Enum):
    """Cycle de vie d'un message assistant (section 27/28).

    La génération tourne dans une tâche de fond indépendante de la
    connexion HTTP du client (voir `app.routers.conversations`) : la base
    de données est la source de vérité, le flux SSE n'est qu'un confort
    d'affichage. Un message reste visible et son statut interrogeable même
    si le flux a été interrompu côté client.
    """

    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class Message(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Seule la version anonymisée d'un message est jamais persistée (section 4)."""

    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[MessageRole] = mapped_column(pg_enum(MessageRole, "message_role"))
    content: Mapped[str] = mapped_column(Text, nullable=False)

    # Métadonnées d'anonymisation (jamais le texte brut d'origine).
    anonymization_applied: Mapped[bool] = mapped_column(default=False)
    anonymization_categories: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    documentation_level: Mapped[DocumentationLevel | None] = mapped_column(
        pg_enum(DocumentationLevel, "documentation_level"), nullable=True
    )
    citations: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[MessageStatus] = mapped_column(
        pg_enum(MessageStatus, "message_status"), default=MessageStatus.COMPLETED
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
