import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.knowledge import DocumentStatus, EvidenceLevel


class KnowledgeSourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    organization_type: str | None = None
    country_or_jurisdiction: str | None = None
    website: str | None = None


class KnowledgeSourceOut(KnowledgeSourceCreate):
    id: uuid.UUID

    model_config = {"from_attributes": True}


class DocumentMetadataUpdate(BaseModel):
    title: str | None = None
    author: str | None = None
    specialty: str | None = None
    anatomical_region: str | None = None
    population: str | None = None
    pathology: str | None = None
    document_type: str | None = None
    evidence_level: EvidenceLevel | None = None
    publication_date: date | None = None
    last_reviewed_date: date | None = None
    version_label: str | None = None
    language: str | None = None
    territory: str | None = None
    official_url: str | None = None
    license_note: str | None = None


class DocumentOut(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    title: str
    author: str | None
    specialty: str
    anatomical_region: str | None
    population: str | None
    pathology: str | None
    document_type: str | None
    evidence_level: EvidenceLevel
    publication_date: date | None
    last_reviewed_date: date | None
    version_label: str | None
    language: str
    territory: str | None
    official_url: str | None
    license_note: str | None
    status: DocumentStatus
    extraction_warning: str | None
    checksum: str
    created_at: datetime
    chunk_count: int = 0

    model_config = {"from_attributes": True}


class ChunkOut(BaseModel):
    id: uuid.UUID
    section_title: str | None
    page_number: int | None
    chunk_index: int
    content: str
    token_count: int

    model_config = {"from_attributes": True}


class TestQueryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)


class TestQueryResultItem(BaseModel):
    chunk_id: uuid.UUID
    document_title: str
    section_title: str | None
    page_number: int | None
    excerpt: str
    lexical_score: float
    vector_score: float
    rerank_score: float


class TestQueryResponse(BaseModel):
    results: list[TestQueryResultItem]


class UserAdminOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    is_active: bool
    is_approved: bool
    created_at: datetime

    model_config = {"from_attributes": True}
