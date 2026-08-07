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


class PedroImportRequest(BaseModel):
    """Import contrôlé PEDro (section 9) : aucun scraping — l'administrateur
    saisit manuellement les champs affichés sur la notice PEDro qu'il
    consulte. Le score PEDro est celui affiché sur la notice, jamais
    recalculé (section 9/22)."""

    pedro_id: str = Field(min_length=1, max_length=32)
    source_id: uuid.UUID
    title: str = Field(min_length=3, max_length=512)
    authors: list[str] = []
    specialty: str = Field(min_length=2, max_length=120)
    publication_type: str | None = None
    category: str | None = None
    pedro_score: int | None = Field(default=None, ge=0, le=10)
    problem: str | None = None
    intervention: str | None = None
    body_part: str | None = None
    subdiscipline: str | None = None
    doi: str | None = None
    pmid: str | None = None
    url: str = Field(min_length=5, max_length=1024)


class DitaImportRequest(BaseModel):
    """Import contrôlé DiTA (section 9) : même politique que PEDro — aucun
    scraping, saisie manuelle par l'administrateur à partir de la notice
    DiTA consultée."""

    dita_id: str = Field(min_length=1, max_length=32)
    source_id: uuid.UUID
    title: str = Field(min_length=3, max_length=512)
    authors: list[str] = []
    specialty: str = Field(min_length=2, max_length=120)
    condition: str | None = None
    diagnostic_test: str | None = None
    doi: str | None = None
    pmid: str | None = None
    url: str = Field(min_length=5, max_length=1024)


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
