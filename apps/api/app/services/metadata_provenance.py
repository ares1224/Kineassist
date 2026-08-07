"""Provenance champ par champ des métadonnées bibliographiques (sections
1-4 du cahier des charges « provenance/versioning/chunks »).

Distinct de `app.services.dedup` (qui décide si un document existe déjà) et
de `SourceProvenance` (une ligne par document, *comment* il a été acquis) :
ce module répond à « d'où vient CHAQUE valeur de métadonnée », et empêche
qu'une valeur fiable soit silencieusement écrasée par une valeur moins
fiable (ex. un DOI extrait d'un PDF ne doit jamais remplacer un DOI
confirmé par Crossref).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sources import DocumentMetadataProvenance, MetadataConfidence, MetadataVerificationMethod, OriginSource

# Hiérarchie de priorité par catégorie de champ (section 2) — un rang plus
# bas gagne la valeur primaire. `LLM_EXTRACTION` n'est JAMAIS retenu comme
# primaire (section 2 : « le LLM ne doit jamais être une source de vérité
# primaire pour une métadonnée bibliographique »), quel que soit son rang
# ci-dessous — il reste listé uniquement pour ordonner les autres sources
# entre elles s'il fallait un jour l'afficher à titre indicatif.
_DOI_PRIORITY = [
    OriginSource.PUBLISHER, OriginSource.CROSSREF, OriginSource.PUBMED,
    OriginSource.EUROPE_PMC, OriginSource.PDF_EXTRACTION, OriginSource.LLM_EXTRACTION,
]
_PMID_PRIORITY = [
    OriginSource.PUBMED, OriginSource.EUROPE_PMC, OriginSource.PDF_EXTRACTION, OriginSource.LLM_EXTRACTION,
]
_PMCID_PRIORITY = [
    OriginSource.PUBMED, OriginSource.EUROPE_PMC, OriginSource.PDF_EXTRACTION, OriginSource.LLM_EXTRACTION,
]
_LICENCE_PRIORITY = [
    OriginSource.PUBLISHER, OriginSource.EUROPE_PMC, OriginSource.PUBMED,
    OriginSource.CROSSREF, OriginSource.LLM_EXTRACTION,
]
_BIBLIOGRAPHIC_PRIORITY = [
    OriginSource.PUBLISHER, OriginSource.PUBMED, OriginSource.CROSSREF,
    OriginSource.EUROPE_PMC, OriginSource.PDF_EXTRACTION, OriginSource.LLM_EXTRACTION,
]

_FIELD_PRIORITY: dict[str, list[OriginSource]] = {
    "doi": _DOI_PRIORITY,
    "pmid": _PMID_PRIORITY,
    "pmcid": _PMCID_PRIORITY,
    "pedro_id": [OriginSource.PEDRO],
    "dita_id": [OriginSource.DITA],
    "license": _LICENCE_PRIORITY,
    "licence": _LICENCE_PRIORITY,
    "title": _BIBLIOGRAPHIC_PRIORITY,
    "authors": _BIBLIOGRAPHIC_PRIORITY,
    "journal": _BIBLIOGRAPHIC_PRIORITY,
    "publisher": _BIBLIOGRAPHIC_PRIORITY,
    "publication_date": _BIBLIOGRAPHIC_PRIORITY,
    "publication_type": _BIBLIOGRAPHIC_PRIORITY,
    "study_design": _BIBLIOGRAPHIC_PRIORITY,
    "open_access": _BIBLIOGRAPHIC_PRIORITY,
    "language": _BIBLIOGRAPHIC_PRIORITY,
    "issn": _BIBLIOGRAPHIC_PRIORITY,
    "canonical_url": _BIBLIOGRAPHIC_PRIORITY,
}
_DEFAULT_PRIORITY = _BIBLIOGRAPHIC_PRIORITY


_WORST_RANK = 1000  # toujours pire que n'importe quelle source listée explicitement


def field_source_rank(field_name: str, source: OriginSource) -> int:
    """Rang de priorité (plus petit = plus fiable) d'une source pour un
    champ donné — utilisé pour choisir la valeur primaire en cas de
    désaccord entre fournisseurs. `LLM_EXTRACTION` obtient toujours le pire
    rang possible, quel que soit le champ (section 2) : jamais implicitement
    préféré à une source non listée pour ce champ. Une source non listée
    pour ce champ obtient un rang juste après les sources listées, mais
    reste toujours strictement meilleure que `LLM_EXTRACTION`.
    """
    if source == OriginSource.LLM_EXTRACTION:
        return _WORST_RANK
    order = [s for s in _FIELD_PRIORITY.get(field_name, _DEFAULT_PRIORITY) if s != OriginSource.LLM_EXTRACTION]
    try:
        return order.index(source)
    except ValueError:
        return len(order)


async def record_field_provenance(
    db: AsyncSession,
    *,
    document_id: uuid.UUID,
    field_name: str,
    field_value: str,
    source_provider: OriginSource,
    verification_method: MetadataVerificationMethod = MetadataVerificationMethod.API_LOOKUP,
    confidence_level: MetadataConfidence | None = None,
    source_url: str | None = None,
    external_identifier: str | None = None,
) -> DocumentMetadataProvenance | None:
    """Enregistre la provenance d'une valeur de métadonnée.

    Idempotent (section 1 : « ne crée pas une nouvelle ligne inutilement à
    chaque synchronisation si la valeur et la source sont identiques ») —
    la contrainte unique posée en migration empêche la ligne redondante ;
    ici on la recherche d'abord pour rafraîchir `verified_at` plutôt que de
    déclencher une violation de contrainte. Retourne `None` sans rien
    écrire si `field_value` est vide (rien à tracer).
    """
    if not field_value:
        return None

    normalized_value = field_value.strip().lower()

    existing = (
        await db.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document_id,
                DocumentMetadataProvenance.field_name == field_name,
                DocumentMetadataProvenance.source_provider == source_provider,
                DocumentMetadataProvenance.field_value == field_value,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.verified_at = datetime.now(timezone.utc)
        return existing

    row = DocumentMetadataProvenance(
        document_id=document_id,
        field_name=field_name,
        field_value=field_value,
        normalized_value=normalized_value,
        source_provider=source_provider,
        source_url=source_url,
        external_identifier=external_identifier,
        verification_method=verification_method,
        confidence_level=confidence_level,
        is_primary=False,
        verified_at=datetime.now(timezone.utc),
    )
    db.add(row)
    await db.flush()

    await _recompute_primary(db, document_id=document_id, field_name=field_name)
    return row


async def _recompute_primary(db: AsyncSession, *, document_id: uuid.UUID, field_name: str) -> None:
    """Redétermine quelle ligne est `is_primary` pour ce (document, champ)
    selon la hiérarchie de priorité (section 7 : ne jamais remplacer une
    métadonnée fiable par une valeur moins fiable). Le LLM n'est jamais
    choisi comme primaire (section 2) ; s'il n'existe aucune autre source,
    aucune ligne n'est marquée primaire plutôt que de faire du LLM une
    vérité par défaut.
    """
    rows = (
        await db.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document_id,
                DocumentMetadataProvenance.field_name == field_name,
            )
        )
    ).scalars().all()
    if not rows:
        return

    eligible = [r for r in rows if r.source_provider != OriginSource.LLM_EXTRACTION]
    if not eligible:
        for r in rows:
            r.is_primary = False
        return

    best = min(eligible, key=lambda r: field_source_rank(field_name, r.source_provider))
    for r in rows:
        r.is_primary = r.id == best.id


async def has_conflicting_values(
    db: AsyncSession, *, document_id: uuid.UUID, field_name: str
) -> bool:
    """Vrai si au moins deux fournisseurs distincts ont fourni des valeurs
    normalisées différentes pour ce champ (section 3 : un conflit doit
    rester visible, jamais résolu en silence).
    """
    rows = (
        await db.execute(
            select(DocumentMetadataProvenance.normalized_value).where(
                DocumentMetadataProvenance.document_id == document_id,
                DocumentMetadataProvenance.field_name == field_name,
            )
        )
    ).scalars().all()
    return len({v for v in rows if v}) > 1
