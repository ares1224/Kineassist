"""Découverte documentaire (PubMed) et liste blanche de domaines de confiance
(sections 3, 9, 14 du cahier des charges).

La découverte ne fait jamais qu'exposer des candidats à un administrateur :
aucune indexation automatique. Voir `app.services.ingestion.ingest_pubmed_article`
pour le détail du statut attribué (jamais directement `validated`).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.deps import require_admin
from app.core.logging import log_event
from app.db.base import get_db
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.sources import TrustedSourceDomain
from app.models.user import User
from app.schemas.admin import DocumentOut
from app.schemas.sources import (
    DoiVerifyRequest,
    DoiVerifyResponse,
    PubMedCandidateOut,
    PubMedDiscoverRequest,
    PubMedDiscoverResponse,
    PubMedImportRequest,
    TrustedDomainCreate,
    TrustedDomainOut,
)
from app.services.ingestion import ingest_pubmed_article
from app.sources.crossref.client import CrossrefClient
from app.sources.pubmed.client import PubMedClient

router = APIRouter(prefix="/admin/sources", tags=["admin-sources-discovery"])
settings = get_settings()


def _new_pubmed_client() -> PubMedClient:
    return PubMedClient(
        api_key=settings.ncbi_api_key or None,
        contact_email=settings.ncbi_contact_email or None,
    )


@router.post("/discover/pubmed", response_model=PubMedDiscoverResponse)
async def discover_pubmed(
    payload: PubMedDiscoverRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    client = _new_pubmed_client()
    try:
        articles = await client.search_and_fetch(payload.query, retmax=payload.retmax)
    finally:
        await client.aclose()

    pmids = [a.pmid for a in articles]
    existing_pmids: set[str] = set()
    if pmids:
        rows = (
            await db.execute(
                select(KnowledgeDocument.pmid).where(KnowledgeDocument.pmid.in_(pmids))
            )
        ).all()
        existing_pmids = {r[0] for r in rows if r[0]}

    log_event("pubmed_discovery", result_count=len(articles))

    return PubMedDiscoverResponse(
        candidates=[
            PubMedCandidateOut(
                **article.model_dump(),
                is_review_or_meta_analysis=article.is_review_or_meta_analysis,
                is_randomized_controlled_trial=article.is_randomized_controlled_trial,
                already_imported=article.pmid in existing_pmids,
            )
            for article in articles
        ]
    )


@router.post("/verify-doi", response_model=DoiVerifyResponse)
async def verify_doi(
    payload: DoiVerifyRequest,
    _admin: User = Depends(require_admin),
):
    """Vérifie l'existence et les métadonnées d'un DOI via Crossref (section 6)
    avant qu'un administrateur ne l'utilise pour renseigner un document.
    """
    client = CrossrefClient(contact_email=settings.ncbi_contact_email or None)
    try:
        work = await client.verify_doi(payload.doi)
    finally:
        await client.aclose()

    if work is None:
        return DoiVerifyResponse(found=False)
    return DoiVerifyResponse(found=True, **work.model_dump())


@router.post("/import/pubmed", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def import_pubmed_article(
    payload: PubMedImportRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    existing = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.pmid == payload.pmid))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cet article PubMed (PMID) a déjà été importé — voir document existant.",
        )

    client = _new_pubmed_client()
    try:
        article = await client.fetch_article_by_pmid(payload.pmid)
    finally:
        await client.aclose()

    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PMID introuvable sur PubMed")

    document = await ingest_pubmed_article(
        db,
        source_id=payload.source_id,
        article=article,
        specialty=payload.specialty,
        anatomical_region=payload.anatomical_region,
        population=payload.population,
        pathology=payload.pathology,
    )
    log_event(
        "pubmed_article_imported",
        document_id=str(document.id),
        pmid=payload.pmid,
        admin_id=str(admin.id),
        retracted=article.is_retracted,
    )
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    data = DocumentOut.model_validate(document, from_attributes=True)
    return data.model_copy(update={"chunk_count": chunk_count})


# --- Liste blanche de domaines de confiance (section 9) ---

domains_router = APIRouter(prefix="/admin/trusted-domains", tags=["admin-trusted-domains"])


@domains_router.get("", response_model=list[TrustedDomainOut])
async def list_trusted_domains(
    db: AsyncSession = Depends(get_db), _admin: User = Depends(require_admin)
):
    stmt = select(TrustedSourceDomain).order_by(TrustedSourceDomain.organization_name)
    return (await db.execute(stmt)).scalars().all()


@domains_router.post("", response_model=TrustedDomainOut, status_code=status.HTTP_201_CREATED)
async def create_trusted_domain(
    payload: TrustedDomainCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    existing = (
        await db.execute(
            select(TrustedSourceDomain).where(TrustedSourceDomain.domain == payload.domain.lower())
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Domaine déjà enregistré")

    domain = TrustedSourceDomain(**{**payload.model_dump(), "domain": payload.domain.lower()})
    db.add(domain)
    await db.commit()
    await db.refresh(domain)
    log_event("trusted_domain_created", domain=domain.domain, admin_id=str(admin.id))
    return domain


@domains_router.post("/{domain_id}/deactivate", response_model=TrustedDomainOut)
async def deactivate_trusted_domain(
    domain_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    domain = (
        await db.execute(select(TrustedSourceDomain).where(TrustedSourceDomain.id == domain_id))
    ).scalar_one_or_none()
    if domain is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domaine introuvable")
    domain.is_active = False
    await db.commit()
    await db.refresh(domain)
    log_event("trusted_domain_deactivated", domain=domain.domain, admin_id=str(admin.id))
    return domain
