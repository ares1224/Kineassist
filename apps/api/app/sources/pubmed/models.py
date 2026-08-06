from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class PubMedArticle(BaseModel):
    """Métadonnées normalisées d'une publication PubMed (section 3).

    `is_retracted` / `has_correction` sont dérivés du type de publication et
    du `CommentsCorrectionsList` renvoyés par `efetch` — jamais devinés.
    """

    pmid: str
    title: str
    abstract: str | None = None
    authors: list[str] = []
    journal: str | None = None
    publication_year: int | None = None
    publication_date: date | None = None
    publication_types: list[str] = []
    doi: str | None = None
    language: str | None = None
    mesh_terms: list[str] = []
    is_retracted: bool = False
    has_correction: bool = False
    retraction_pmid: str | None = None
    full_text_available: bool = False
    pubmed_url: str

    @property
    def is_review_or_meta_analysis(self) -> bool:
        lowered = {t.lower() for t in self.publication_types}
        return bool(lowered & {"systematic review", "meta-analysis", "review"})

    @property
    def is_randomized_controlled_trial(self) -> bool:
        return "randomized controlled trial" in {t.lower() for t in self.publication_types}
