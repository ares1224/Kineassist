import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_admin
from app.core.logging import log_event
from app.db.base import get_db
from app.models.knowledge import (
    DocumentStatus,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
)
from app.models.user import User
from app.rag.fusion import get_reranker
from app.rag.retrieval import hybrid_search
from app.schemas.admin import (
    ChunkOut,
    DocumentMetadataUpdate,
    DocumentOut,
    KnowledgeSourceCreate,
    KnowledgeSourceOut,
    TestQueryRequest,
    TestQueryResponse,
    TestQueryResultItem,
)
from app.services.ingestion import archive_document, ingest_document, reject_document, validate_document

router = APIRouter(prefix="/admin/documents", tags=["admin-documents"])
sources_router = APIRouter(prefix="/admin/sources", tags=["admin-sources"])

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 Mo


@sources_router.post("", response_model=KnowledgeSourceOut, status_code=status.HTTP_201_CREATED)
async def create_source(
    payload: KnowledgeSourceCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    source = KnowledgeSource(**payload.model_dump())
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


@sources_router.get("", response_model=list[KnowledgeSourceOut])
async def list_sources(db: AsyncSession = Depends(get_db), _admin: User = Depends(require_admin)):
    return (await db.execute(select(KnowledgeSource).order_by(KnowledgeSource.name))).scalars().all()


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    source_id: uuid.UUID = Form(...),
    title: str = Form(...),
    specialty: str = Form(...),
    author: str | None = Form(default=None),
    anatomical_region: str | None = Form(default=None),
    population: str | None = Form(default=None),
    pathology: str | None = Form(default=None),
    document_type: str | None = Form(default=None),
    evidence_level: str = Form(default="unknown"),
    territory: str | None = Form(default=None),
    official_url: str | None = Form(default=None),
    license_note: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Fichier trop volumineux")
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Fichier vide")

    try:
        document = await ingest_document(
            db,
            source_id=source_id,
            filename=file.filename or "document",
            content_type=file.content_type,
            raw_bytes=raw_bytes,
            metadata={
                "title": title,
                "author": author,
                "specialty": specialty,
                "anatomical_region": anatomical_region,
                "population": population,
                "pathology": pathology,
                "document_type": document_type,
                "evidence_level": evidence_level,
                "territory": territory,
                "official_url": official_url,
                "license_note": license_note,
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    log_event("document_ingested", document_id=str(document.id), admin_id=str(admin.id))
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


def _document_out(document: KnowledgeDocument, chunk_count: int) -> DocumentOut:
    data = DocumentOut.model_validate(document, from_attributes=True)
    return data.model_copy(update={"chunk_count": chunk_count})


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    status_filter: DocumentStatus | None = None,
    specialty: str | None = None,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    stmt = select(KnowledgeDocument, func.count(KnowledgeChunk.id)).outerjoin(
        KnowledgeChunk, KnowledgeChunk.document_id == KnowledgeDocument.id
    ).group_by(KnowledgeDocument.id).order_by(KnowledgeDocument.created_at.desc())
    if status_filter:
        stmt = stmt.where(KnowledgeDocument.status == status_filter)
    if specialty:
        stmt = stmt.where(KnowledgeDocument.specialty == specialty)
    rows = (await db.execute(stmt)).all()
    return [_document_out(doc, count) for doc, count in rows]


async def _get_document_or_404(db: AsyncSession, document_id: uuid.UUID) -> KnowledgeDocument:
    document = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id))
    ).scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document introuvable")
    return document


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID, db: AsyncSession = Depends(get_db), _admin: User = Depends(require_admin)
):
    document = await _get_document_or_404(db, document_id)
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_document_metadata(
    document_id: uuid.UUID,
    payload: DocumentMetadataUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    document = await _get_document_or_404(db, document_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(document, field, value)
    await db.commit()
    await db.refresh(document)
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


@router.post("/{document_id}/validate", response_model=DocumentOut)
async def validate(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    document = await _get_document_or_404(db, document_id)
    await validate_document(db, document, admin.id)
    log_event("document_validated", document_id=str(document.id), admin_id=str(admin.id))
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


@router.post("/{document_id}/archive", response_model=DocumentOut)
async def archive(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    document = await _get_document_or_404(db, document_id)
    await archive_document(db, document)
    log_event("document_archived", document_id=str(document.id), admin_id=str(admin.id))
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


@router.post("/{document_id}/reject", response_model=DocumentOut)
async def reject(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Rejette un document candidat (section 11) : il reste tracé en base
    (checksum/PMID) pour ne pas être re-proposé par un futur passage
    d'acquisition, mais n'est plus jamais éligible à la génération.
    """
    document = await _get_document_or_404(db, document_id)
    await reject_document(db, document)
    log_event("document_rejected", document_id=str(document.id), admin_id=str(admin.id))
    chunk_count = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
        )
    ).scalar_one()
    return _document_out(document, chunk_count)


@router.get("/{document_id}/chunks", response_model=list[ChunkOut])
async def list_chunks(
    document_id: uuid.UUID, db: AsyncSession = Depends(get_db), _admin: User = Depends(require_admin)
):
    await _get_document_or_404(db, document_id)
    stmt = (
        select(KnowledgeChunk)
        .where(KnowledgeChunk.document_id == document_id)
        .order_by(KnowledgeChunk.chunk_index)
    )
    return (await db.execute(stmt)).scalars().all()


@router.post("/test-query", response_model=TestQueryResponse)
async def test_query(
    payload: TestQueryRequest, db: AsyncSession = Depends(get_db), _admin: User = Depends(require_admin)
):
    """Permet à un administrateur de tester la récupération sur l'index validé
    (section 20) avant de faire confiance à une source pour la génération.
    """
    candidates = await hybrid_search(db, payload.query, candidate_k=max(payload.top_k, 20))
    reranked = get_reranker().score(payload.query, candidates)
    top = reranked[: payload.top_k]
    return TestQueryResponse(
        results=[
            TestQueryResultItem(
                chunk_id=uuid.UUID(c.chunk_id),
                document_title=c.document_title,
                section_title=c.section_title,
                page_number=c.page_number,
                excerpt=c.content[:500],
                lexical_score=c.lexical_score,
                vector_score=c.vector_score,
                rerank_score=c.rerank_score,
            )
            for c in top
        ]
    )
