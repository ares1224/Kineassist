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
from app.models.sources import OriginSource
from app.schemas.sources import (
    DitaImportRequest,
    DoiVerifyRequest,
    DoiVerifyResponse,
    PedroImportRequest,
    PubMedCandidateOut,
    PubMedDiscoverRequest,
    PubMedDiscoverResponse,
    PubMedImportRequest,
    TrustedDomainCreate,
    TrustedDomainOut,
)
from app.services.dedup import find_existing_document
from app.services.ingestion import ingest_manual_candidate, ingest_pubmed_article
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


@router.post("/import/pedro", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def import_pedro_record(
    payload: PedroImportRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Import contrôlé PEDro (section 9) : aucun scraping — l'administrateur
    saisit les champs affichés sur la notice PEDro qu'il consulte. Le DOI,
    s'il est fourni, est vérifié via Crossref avant création ; un échec de
    vérification n'empêche pas l'import (la notice PEDro reste la source),
    mais est consigné comme avertissement.
    """
    existing = await find_existing_document(
        db, doi=payload.doi, pmid=payload.pmid, pedro_id=payload.pedro_id, title=payload.title
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document déjà connu (id={existing.id}) — voir document existant plutôt que réimporter.",
        )

    doi_warning = None
    if payload.doi:
        client = CrossrefClient(contact_email=settings.ncbi_contact_email or None)
        try:
            work = await client.verify_doi(payload.doi)
            if work is None:
                doi_warning = "DOI introuvable sur Crossref au moment de l'import."
        except Exception:  # noqa: BLE001 — la vérification est un bonus, pas un blocage
            doi_warning = "Vérification Crossref du DOI indisponible au moment de l'import."
        finally:
            await client.aclose()

    document = await ingest_manual_candidate(
        db,
        source_id=payload.source_id,
        title=payload.title,
        authors=payload.authors,
        specialty=payload.specialty,
        official_url=payload.url,
        origin_source=OriginSource.PEDRO,
        domain="pedro.org.au",
        doi=payload.doi,
        pmid=payload.pmid,
        pedro_id=payload.pedro_id,
        pedro_score=payload.pedro_score,
        publication_type=payload.publication_type,
        anatomical_region=payload.body_part,
        pathology=payload.problem,
        intervention=payload.intervention,
        subspecialty=payload.subdiscipline,
        extra_notes=(
            f"Catégorie PEDro : {payload.category}" if payload.category else None
        ),
    )
    if doi_warning:
        document.extraction_warning = f"{document.extraction_warning} {doi_warning}"
        await db.commit()
        await db.refresh(document)

    log_event(
        "pedro_record_imported", document_id=str(document.id), pedro_id=payload.pedro_id,
        admin_id=str(admin.id),
    )
    data = DocumentOut.model_validate(document, from_attributes=True)
    return data.model_copy(update={"chunk_count": 1})


@router.post("/import/dita", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def import_dita_record(
    payload: DitaImportRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Import contrôlé DiTA (section 9) : même politique que `import_pedro_record`."""
    existing = await find_existing_document(
        db, doi=payload.doi, pmid=payload.pmid, dita_id=payload.dita_id, title=payload.title
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document déjà connu (id={existing.id}) — voir document existant plutôt que réimporter.",
        )

    doi_warning = None
    if payload.doi:
        client = CrossrefClient(contact_email=settings.ncbi_contact_email or None)
        try:
            work = await client.verify_doi(payload.doi)
            if work is None:
                doi_warning = "DOI introuvable sur Crossref au moment de l'import."
        except Exception:  # noqa: BLE001
            doi_warning = "Vérification Crossref du DOI indisponible au moment de l'import."
        finally:
            await client.aclose()

    document = await ingest_manual_candidate(
        db,
        source_id=payload.source_id,
        title=payload.title,
        authors=payload.authors,
        specialty=payload.specialty,
        official_url=payload.url,
        origin_source=OriginSource.OTHER,
        domain="dita.org.au",
        doi=payload.doi,
        pmid=payload.pmid,
        dita_id=payload.dita_id,
        pathology=payload.condition,
        intervention=payload.diagnostic_test,
        extra_notes=(
            f"Test diagnostique étudié : {payload.diagnostic_test}" if payload.diagnostic_test else None
        ),
    )
    if doi_warning:
        document.extraction_warning = f"{document.extraction_warning} {doi_warning}"
        await db.commit()
        await db.refresh(document)

    log_event(
        "dita_record_imported", document_id=str(document.id), dita_id=payload.dita_id,
        admin_id=str(admin.id),
    )
    data = DocumentOut.model_validate(document, from_attributes=True)
    return data.model_copy(update={"chunk_count": 1})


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
