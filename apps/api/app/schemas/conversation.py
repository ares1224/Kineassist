import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.message import DocumentationLevel, MessageRole, MessageStatus


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class CitationOut(BaseModel):
    ref: int
    document_id: uuid.UUID
    chunk_id: uuid.UUID
    document_title: str
    organization: str | None = None
    year: int | None = None
    section: str | None = None
    page: int | None = None
    excerpt: str
    official_url: str | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    documentation_level: DocumentationLevel | None = None
    citations: list[CitationOut] | None = None
    status: MessageStatus = MessageStatus.COMPLETED
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = []


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class PIIPreviewRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class PIIPreviewMatch(BaseModel):
    category: str
    tag: str
    excerpt: str


class PIIPreviewResponse(BaseModel):
    risk_level: str
    blocked: bool
    matches: list[PIIPreviewMatch]
    cleaned_preview: str | None = None
