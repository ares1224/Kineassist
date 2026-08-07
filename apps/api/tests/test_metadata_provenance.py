"""Tests pour la provenance champ par champ (app.services.metadata_provenance).

Nécessite PostgreSQL (voir conftest.py, skip sinon) — la logique dépend de
la contrainte d'unicité posée en migration 0010 et de requêtes réelles.
"""

from sqlalchemy import select

from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.sources import DocumentMetadataProvenance, MetadataVerificationMethod, OriginSource
from app.services.metadata_provenance import (
    field_source_rank,
    has_conflicting_values,
    record_field_provenance,
)


def test_doi_priority_favors_publisher_over_pdf_extraction():
    assert field_source_rank("doi", OriginSource.PUBLISHER) < field_source_rank("doi", OriginSource.PDF_EXTRACTION)
    assert field_source_rank("doi", OriginSource.CROSSREF) < field_source_rank("doi", OriginSource.PUBMED)


def test_llm_extraction_always_ranked_last_for_any_field():
    for field in ("doi", "pmid", "title", "license"):
        ranks = [field_source_rank(field, s) for s in OriginSource if s != OriginSource.LLM_EXTRACTION]
        llm_rank = field_source_rank(field, OriginSource.LLM_EXTRACTION)
        assert llm_rank >= max(ranks, default=0)


async def _make_document(db) -> KnowledgeDocument:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db.add(source)
    await db.flush()
    document = KnowledgeDocument(
        source_id=source.id, title="Doc test provenance", specialty="vestibular", checksum="prov-1",
    )
    db.add(document)
    await db.flush()
    return document


async def test_record_field_provenance_sets_first_source_as_primary(db_session):
    document = await _make_document(db_session)
    row = await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/abc",
        source_provider=OriginSource.PUBMED, verification_method=MetadataVerificationMethod.API_LOOKUP,
    )
    await db_session.commit()
    assert row.is_primary is True


async def test_higher_priority_source_becomes_primary_without_deleting_lower_priority_row(db_session):
    document = await _make_document(db_session)
    await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/from-pdf",
        source_provider=OriginSource.PDF_EXTRACTION,
    )
    await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/from-crossref",
        source_provider=OriginSource.CROSSREF,
    )
    await db_session.commit()

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document.id,
                DocumentMetadataProvenance.field_name == "doi",
            )
        )
    ).scalars().all()
    assert len(rows) == 2  # les deux valeurs sont conservées, aucune écrasée
    primary = next(r for r in rows if r.is_primary)
    assert primary.source_provider == OriginSource.CROSSREF
    assert primary.field_value == "10.1000/from-crossref"


async def test_lower_priority_source_arriving_after_does_not_steal_primary(db_session):
    document = await _make_document(db_session)
    await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/from-crossref",
        source_provider=OriginSource.CROSSREF,
    )
    await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/from-pdf",
        source_provider=OriginSource.PDF_EXTRACTION,
    )
    await db_session.commit()

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document.id,
                DocumentMetadataProvenance.field_name == "doi",
            )
        )
    ).scalars().all()
    primary = next(r for r in rows if r.is_primary)
    assert primary.source_provider == OriginSource.CROSSREF


async def test_llm_extraction_never_becomes_primary_even_alone(db_session):
    document = await _make_document(db_session)
    row = await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="10.1000/guessed",
        source_provider=OriginSource.LLM_EXTRACTION,
        verification_method=MetadataVerificationMethod.LLM_ASSISTED,
    )
    await db_session.commit()
    assert row.is_primary is False


async def test_repeated_sync_with_same_value_and_source_does_not_duplicate_row(db_session):
    document = await _make_document(db_session)
    await record_field_provenance(
        db_session, document_id=document.id, field_name="pmid", field_value="12345678",
        source_provider=OriginSource.PUBMED,
    )
    await record_field_provenance(
        db_session, document_id=document.id, field_name="pmid", field_value="12345678",
        source_provider=OriginSource.PUBMED,
    )
    await db_session.commit()

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document.id,
                DocumentMetadataProvenance.field_name == "pmid",
            )
        )
    ).scalars().all()
    assert len(rows) == 1


async def test_conflicting_values_detected_across_providers(db_session):
    document = await _make_document(db_session)
    await record_field_provenance(
        db_session, document_id=document.id, field_name="publication_date", field_value="2022-01-01",
        source_provider=OriginSource.CROSSREF,
    )
    assert await has_conflicting_values(db_session, document_id=document.id, field_name="publication_date") is False

    await record_field_provenance(
        db_session, document_id=document.id, field_name="publication_date", field_value="2022-03-15",
        source_provider=OriginSource.PUBMED,
    )
    await db_session.commit()
    assert await has_conflicting_values(db_session, document_id=document.id, field_name="publication_date") is True


async def test_empty_field_value_is_not_recorded(db_session):
    document = await _make_document(db_session)
    row = await record_field_provenance(
        db_session, document_id=document.id, field_name="doi", field_value="",
        source_provider=OriginSource.PUBMED,
    )
    assert row is None
