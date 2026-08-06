from __future__ import annotations

from pydantic import BaseModel


class CrossrefWork(BaseModel):
    """Métadonnées normalisées d'un enregistrement Crossref (section 6/30).

    Sert à vérifier l'existence et l'identité d'un DOI avant d'accepter un
    document dans la base — jamais à évaluer sa pertinence clinique.
    """

    doi: str
    title: str | None = None
    authors: list[str] = []
    container_title: str | None = None  # revue / conférence
    publisher: str | None = None
    published_year: int | None = None
    work_type: str | None = None
    url: str | None = None
    is_retracted: bool = False
    member_id: str | None = None
