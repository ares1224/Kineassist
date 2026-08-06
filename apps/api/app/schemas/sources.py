import uuid
from datetime import date

from pydantic import BaseModel, Field

from app.models.sources import SourceCategory
from app.models.knowledge import SourcePriorityLevel


class TrustedDomainCreate(BaseModel):
    domain: str = Field(min_length=3, max_length=255)
    organization_name: str = Field(min_length=2, max_length=255)
    source_category: SourceCategory = SourceCategory.OTHER
    trust_level: SourcePriorityLevel = SourcePriorityLevel.UNKNOWN
    country: str | None = None
    specialties: list[str] | None = None
    requires_manual_review: bool = True


class TrustedDomainOut(TrustedDomainCreate):
    id: uuid.UUID
    is_active: bool

    model_config = {"from_attributes": True}


class PubMedDiscoverRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    retmax: int = Field(default=10, ge=1, le=50)


class PubMedCandidateOut(BaseModel):
    pmid: str
    title: str
    abstract: str | None
    authors: list[str]
    journal: str | None
    publication_year: int | None
    publication_date: date | None
    publication_types: list[str]
    doi: str | None
    is_retracted: bool
    has_correction: bool
    full_text_available: bool
    pubmed_url: str
    is_review_or_meta_analysis: bool
    is_randomized_controlled_trial: bool
    already_imported: bool = False


class PubMedDiscoverResponse(BaseModel):
    candidates: list[PubMedCandidateOut]


class PubMedImportRequest(BaseModel):
    pmid: str = Field(min_length=1, max_length=32)
    source_id: uuid.UUID
    specialty: str = Field(min_length=2, max_length=120)
    anatomical_region: str | None = None
    population: str | None = None
    pathology: str | None = None


class DoiVerifyRequest(BaseModel):
    doi: str = Field(min_length=3, max_length=255)


class DoiVerifyResponse(BaseModel):
    found: bool
    doi: str | None = None
    title: str | None = None
    authors: list[str] = []
    container_title: str | None = None
    publisher: str | None = None
    published_year: int | None = None
    work_type: str | None = None
    url: str | None = None
    is_retracted: bool = False
