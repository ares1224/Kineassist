"""Tests d'intégration : dédoublonnage multi-sources (section 18) — nécessite
PostgreSQL (voir conftest.py, skip sinon)."""

import pytest

from app.models.knowledge import DocumentStatus, KnowledgeDocument, KnowledgeSource
from app.models.sources import ExternalReferenceType
from app.services.dedup import (
    find_existing_document,
    normalize_doi,
    normalize_title,
    register_external_reference,
)


def test_normalize_doi_strips_prefixes_and_case():
    assert normalize_doi("https://doi.org/10.1002/MSC.1538") == "10.1002/msc.1538"
    assert normalize_doi("doi:10.1002/MSC.1538") == "10.1002/msc.1538"
    assert normalize_doi(" 10.1002/msc.1538 ") == "10.1002/msc.1538"


def test_normalize_title_strips_punctuation_and_case():
    a = normalize_title("Effects of Exercise on Knee Osteoarthritis: A Systematic Review.")
    b = normalize_title("effects of exercise on knee osteoarthritis a systematic review")
    assert a == b


async def _make_source(db) -> KnowledgeSource:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db.add(source)
    await db.flush()
    return source


async def test_find_existing_document_by_doi(db_session):
    source = await _make_source(db_session)
    doc = KnowledgeDocument(
        source_id=source.id, title="Étude X", specialty="musculosquelettique", checksum="c",
        status=DocumentStatus.CLINICAL_REVIEW, doi="10.1002/msc.1538",
    )
    db_session.add(doc)
    await db_session.commit()

    found = await find_existing_document(db_session, doi="https://doi.org/10.1002/MSC.1538")
    assert found is not None
    assert found.id == doc.id


async def test_find_existing_document_by_pmid(db_session):
    source = await _make_source(db_session)
    doc = KnowledgeDocument(
        source_id=source.id, title="Étude Y", specialty="musculosquelettique", checksum="c",
        status=DocumentStatus.CLINICAL_REVIEW, pmid="33666347",
    )
    db_session.add(doc)
    await db_session.commit()

    found = await find_existing_document(db_session, pmid="33666347")
    assert found is not None
    assert found.id == doc.id


async def test_find_existing_document_via_external_reference(db_session):
    """Un document importé via PubMed doit être retrouvé par son PMCID
    Europe PMC une fois la référence externe enregistrée (section 18)."""
    source = await _make_source(db_session)
    doc = KnowledgeDocument(
        source_id=source.id, title="Étude Z", specialty="musculosquelettique", checksum="c",
        status=DocumentStatus.CLINICAL_REVIEW, pmid="33666347",
    )
    db_session.add(doc)
    await db_session.flush()
    await register_external_reference(
        db_session, document_id=doc.id, source_type=ExternalReferenceType.EUROPE_PMC,
        external_id="PMC7961510", url="https://europepmc.org/article/MED/33666347",
    )
    await db_session.commit()

    found = await find_existing_document(db_session, pmcid="PMC7961510")
    assert found is not None
    assert found.id == doc.id


async def test_find_existing_document_by_normalized_title_fallback(db_session):
    source = await _make_source(db_session)
    doc = KnowledgeDocument(
        source_id=source.id,
        title="Effects of Exercise on Knee Osteoarthritis: A Systematic Review.",
        specialty="musculosquelettique", checksum="c", status=DocumentStatus.CLINICAL_REVIEW,
    )
    db_session.add(doc)
    await db_session.commit()

    found = await find_existing_document(
        db_session, title="effects of exercise on knee osteoarthritis a systematic review"
    )
    assert found is not None
    assert found.id == doc.id


async def test_find_existing_document_returns_none_when_no_match(db_session):
    found = await find_existing_document(db_session, doi="10.9999/nonexistent", pmid="00000000")
    assert found is None


async def test_register_external_reference_is_idempotent(db_session):
    from sqlalchemy import select

    from app.models.sources import ExternalReference

    source = await _make_source(db_session)
    doc = KnowledgeDocument(
        source_id=source.id, title="Étude W", specialty="musculosquelettique", checksum="c",
        status=DocumentStatus.CLINICAL_REVIEW,
    )
    db_session.add(doc)
    await db_session.flush()

    await register_external_reference(
        db_session, document_id=doc.id, source_type=ExternalReferenceType.PEDRO, external_id="12345",
    )
    await register_external_reference(
        db_session, document_id=doc.id, source_type=ExternalReferenceType.PEDRO, external_id="12345",
    )
    await db_session.commit()  # ne doit pas lever de violation de contrainte unique

    rows = (
        await db_session.execute(
            select(ExternalReference).where(ExternalReference.document_id == doc.id)
        )
    ).scalars().all()
    assert len(rows) == 1

    found = await find_existing_document(db_session, pedro_id="12345")
    assert found is not None
    assert found.id == doc.id
