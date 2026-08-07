"""Détection de doublons multi-sources (section 18 du cahier des charges
« base de connaissances »).

Un même article indexé simultanément dans PubMed, Europe PMC et PEDro doit
devenir un seul `KnowledgeDocument` avec plusieurs `ExternalReference`,
jamais trois documents distincts. La résolution se fait par identifiant
exact (DOI, PMID, PMCID, PEDro ID, DiTA ID) puis, en dernier recours, par
titre normalisé — jamais par similarité floue de contenu (qui risquerait de
fusionner deux études réellement distinctes).
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeDocument
from app.models.sources import ExternalReference, ExternalReferenceType

_TITLE_PUNCTUATION_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_doi(doi: str) -> str:
    return (
        doi.strip()
        .lower()
        .removeprefix("https://doi.org/")
        .removeprefix("http://doi.org/")
        .removeprefix("doi:")
    )


def normalize_title(title: str) -> str:
    lowered = title.strip().lower()
    no_punctuation = _TITLE_PUNCTUATION_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", no_punctuation).strip()


async def find_existing_document(
    db: AsyncSession,
    *,
    doi: str | None = None,
    pmid: str | None = None,
    pmcid: str | None = None,
    pedro_id: str | None = None,
    dita_id: str | None = None,
    title: str | None = None,
) -> KnowledgeDocument | None:
    """Recherche un document déjà connu par n'importe lequel des identifiants
    fournis. Retourne le premier trouvé (ordre de fiabilité décroissante :
    DOI > PMID > PMCID > PEDro > DiTA > titre normalisé).
    """
    normalized_doi = normalize_doi(doi) if doi else None

    direct_conditions = []
    if normalized_doi:
        direct_conditions.append(KnowledgeDocument.doi == normalized_doi)
    if pmid:
        direct_conditions.append(KnowledgeDocument.pmid == pmid)
    if pmcid:
        direct_conditions.append(KnowledgeDocument.pmcid == pmcid)
    if pedro_id:
        direct_conditions.append(KnowledgeDocument.pedro_id == pedro_id)
    if dita_id:
        direct_conditions.append(KnowledgeDocument.dita_id == dita_id)

    if direct_conditions:
        found = (
            await db.execute(select(KnowledgeDocument).where(or_(*direct_conditions)))
        ).scalars().first()
        if found is not None:
            return found

    external_id_conditions = []
    if normalized_doi:
        external_id_conditions.append(
            (ExternalReferenceType.CROSSREF, normalized_doi)
        )
    if pmid:
        external_id_conditions.append((ExternalReferenceType.PUBMED, pmid))
    if pmcid:
        external_id_conditions.append((ExternalReferenceType.EUROPE_PMC, pmcid))
    if pedro_id:
        external_id_conditions.append((ExternalReferenceType.PEDRO, pedro_id))
    if dita_id:
        external_id_conditions.append((ExternalReferenceType.DITA, dita_id))

    for source_type, external_id in external_id_conditions:
        ref = (
            await db.execute(
                select(ExternalReference).where(
                    ExternalReference.source_type == source_type,
                    ExternalReference.external_id == external_id,
                )
            )
        ).scalar_one_or_none()
        if ref is not None:
            found = await db.get(KnowledgeDocument, ref.document_id)
            if found is not None:
                return found

    if title:
        normalized = normalize_title(title)
        if normalized:
            candidates = (await db.execute(select(KnowledgeDocument))).scalars().all()
            for candidate in candidates:
                if normalize_title(candidate.title) == normalized:
                    return candidate

    return None


async def register_external_reference(
    db: AsyncSession,
    *,
    document_id: uuid.UUID,
    source_type: ExternalReferenceType,
    external_id: str,
    url: str | None = None,
) -> None:
    """Enregistre une référence externe supplémentaire pour un document déjà
    existant (ex. document importé depuis PubMed, retrouvé aussi via Europe
    PMC) — idempotent : ne crée jamais de doublon pour le même couple
    (source, identifiant).
    """
    existing = (
        await db.execute(
            select(ExternalReference).where(
                ExternalReference.source_type == source_type,
                ExternalReference.external_id == external_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    db.add(
        ExternalReference(
            document_id=document_id, source_type=source_type, external_id=external_id, url=url
        )
    )
