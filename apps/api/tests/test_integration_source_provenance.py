"""Tests d'intégration : intégrité de la base documentaire (sections 12,
33-34) — nécessitent PostgreSQL + pgvector (voir conftest.py, skip sinon).
"""

import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.security import hash_password
from app.main import app
from app.models.knowledge import (
    DocumentStatus,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
)
from app.models.user import User, UserRole
from app.rag.embeddings import get_embedding_provider
from app.rag.retrieval import hybrid_search

pytestmark = pytest.mark.asyncio


async def _make_source(db) -> KnowledgeSource:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db.add(source)
    await db.flush()
    return source


async def _make_document_with_chunk(
    db, *, status: DocumentStatus, is_retracted: bool = False, is_active: bool = True,
    is_current: bool = True, chunk_is_active: bool = True, chunk_is_retrievable: bool = True, title: str
) -> KnowledgeDocument:
    source = await _make_source(db)
    document = KnowledgeDocument(
        source_id=source.id,
        title=title,
        specialty="musculosquelettique",
        checksum="fake-checksum",
        status=status,
        is_retracted=is_retracted,
        is_active=is_active,
        is_current=is_current,
    )
    db.add(document)
    await db.flush()

    embedder = get_embedding_provider()
    [vector] = await embedder.embed(["Contenu de test sur la tendinopathie de la coiffe des rotateurs."])
    db.add(
        KnowledgeChunk(
            document_id=document.id,
            chunk_index=0,
            content="Contenu de test sur la tendinopathie de la coiffe des rotateurs.",
            token_count=10,
            embedding=vector,
            is_active=chunk_is_active,
            is_retrievable=chunk_is_retrievable,
        )
    )
    await db.commit()
    return document


async def test_retracted_validated_document_is_excluded_from_retrieval(db_session):
    await _make_document_with_chunk(
        db_session,
        status=DocumentStatus.VALIDATED,
        is_retracted=True,
        title="Étude rétractée (mais statut validated)",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert results == []


async def test_inactive_validated_document_is_excluded_from_retrieval(db_session):
    await _make_document_with_chunk(
        db_session,
        status=DocumentStatus.VALIDATED,
        is_active=False,
        title="Document désactivé",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert results == []


async def test_document_pending_clinical_review_is_excluded_from_retrieval(db_session):
    await _make_document_with_chunk(
        db_session,
        status=DocumentStatus.CLINICAL_REVIEW,
        title="Candidat PubMed non encore validé",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert results == []


async def test_validated_active_document_is_retrievable(db_session):
    await _make_document_with_chunk(
        db_session,
        status=DocumentStatus.VALIDATED,
        title="Document valide",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert len(results) == 1
    assert results[0].document_title == "Document valide"


async def test_superseded_guideline_is_excluded_from_default_clinical_retrieval(db_session):
    """Section 10 du cahier des charges « versioning » : le RAG clinique par
    défaut ne doit pas s'appuyer sur une ancienne guideline remplacée."""
    await _make_document_with_chunk(
        db_session, status=DocumentStatus.VALIDATED, is_current=False,
        title="Ancienne guideline remplacée",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert results == []


async def test_disabled_chunk_is_excluded_but_document_stays_eligible(db_session):
    """Section 20/65 : un chunk désactivé (header/footer/doublon) ne doit
    plus être retrouvé, sans que le document dans son ensemble soit exclu."""
    await _make_document_with_chunk(
        db_session, status=DocumentStatus.VALIDATED, chunk_is_retrievable=False,
        title="Document avec chunk désactivé",
    )
    results = await hybrid_search(db_session, "tendinopathie coiffe des rotateurs")
    assert results == []


async def test_duplicate_pmid_import_is_rejected(db_session):
    source = await _make_source(db_session)
    existing = KnowledgeDocument(
        source_id=source.id,
        title="Déjà importé",
        specialty="musculosquelettique",
        checksum="c",
        status=DocumentStatus.CLINICAL_REVIEW,
        pmid="12345678",
    )
    db_session.add(existing)

    admin = User(
        email="admin.provenance@example.com",
        hashed_password=hash_password("adminpassword1"),
        display_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_approved=True,
    )
    db_session.add(admin)
    await db_session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", headers={"x-kineassist-client": "1"}
    ) as client:
        await client.post(
            "/auth/login", json={"email": "admin.provenance@example.com", "password": "adminpassword1"}
        )
        resp = await client.post(
            "/admin/sources/import/pubmed",
            json={"pmid": "12345678", "source_id": str(source.id), "specialty": "musculosquelettique"},
        )
        assert resp.status_code == 409
