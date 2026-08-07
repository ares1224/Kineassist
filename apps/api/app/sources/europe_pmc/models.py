from __future__ import annotations

from pydantic import BaseModel


class EuropePmcArticle(BaseModel):
    """Métadonnées normalisées d'un résultat Europe PMC (section 8).

    `is_open_access`/`licence`/`full_text_url` renseignent la disponibilité
    réelle du texte intégral (section 6) — un accès en ligne ne signifie pas
    automatiquement une licence de réutilisation permissive : la licence
    précise doit toujours être enregistrée séparément, jamais déduite.
    """

    source_id: str
    pmid: str | None = None
    pmcid: str | None = None
    doi: str | None = None
    title: str
    abstract: str | None = None
    authors: list[str] = []
    journal: str | None = None
    publication_year: int | None = None
    publication_types: list[str] = []
    mesh_terms: list[str] = []
    is_open_access: bool = False
    licence: str | None = None
    full_text_url: str | None = None
    europepmc_url: str

    @property
    def is_review_or_meta_analysis(self) -> bool:
        lowered = {t.lower() for t in self.publication_types}
        return bool(lowered & {"systematic review", "meta-analysis", "review"})

    @property
    def is_randomized_controlled_trial(self) -> bool:
        return "randomized controlled trial" in {t.lower() for t in self.publication_types}
