"""Tests pour app.knowledge.backfill_metadata_provenance."""

from datetime import date, datetime, timezone

from sqlalchemy import select

from app.knowledge.backfill_metadata_provenance import backfill_metadata_provenance
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.sources import (
    AcquisitionMethod,
    DocumentMetadataProvenance,
    OriginSource,
    SourceProvenance,
)


async def _make_source(db) -> KnowledgeSource:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db.add(source)
    await db.flush()
    return source


async def test_backfill_infers_source_from_existing_source_provenance(db_session):
    source = await _make_source(db_session)
    document = KnowledgeDocument(
        source_id=source.id, title="Étude test backfill", specialty="vestibular", checksum="bf-1",
        doi="10.1000/bf1", pmid="11112222", publication_date=date(2021, 5, 1),
    )
    db_session.add(document)
    await db_session.flush()
    db_session.add(
        SourceProvenance(
            document_id=document.id, origin_source=OriginSource.PUBMED,
            acquisition_method=AcquisitionMethod.API_FETCH, acquired_at=datetime.now(timezone.utc),
        )
    )
    await db_session.commit()

    report = await backfill_metadata_provenance(dry_run=False)
    assert report.documents_processed >= 1

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(DocumentMetadataProvenance.document_id == document.id)
        )
    ).scalars().all()
    fields = {r.field_name: r.source_provider for r in rows}
    assert fields["doi"] == OriginSource.PUBMED
    assert fields["pmid"] == OriginSource.PUBMED
    assert all(r.is_primary for r in rows)


async def test_backfill_marks_documents_without_source_provenance_as_legacy_unknown(db_session):
    source = await _make_source(db_session)
    document = KnowledgeDocument(
        source_id=source.id, title="Document historique sans provenance", specialty="musculoskeletal",
        checksum="bf-2", doi="10.1000/bf2",
    )
    db_session.add(document)
    await db_session.commit()

    await backfill_metadata_provenance(dry_run=False)

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(DocumentMetadataProvenance.document_id == document.id)
        )
    ).scalars().all()
    doi_row = next(r for r in rows if r.field_name == "doi")
    assert doi_row.source_provider == OriginSource.LEGACY_UNKNOWN


async def test_backfill_dry_run_writes_nothing(db_session):
    source = await _make_source(db_session)
    document = KnowledgeDocument(
        source_id=source.id, title="Document dry-run", specialty="vestibular",
        checksum="bf-3", doi="10.1000/bf3",
    )
    db_session.add(document)
    await db_session.commit()

    await backfill_metadata_provenance(dry_run=True)

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(DocumentMetadataProvenance.document_id == document.id)
        )
    ).scalars().all()
    assert rows == []


async def test_backfill_is_idempotent_no_duplicate_rows_on_rerun(db_session):
    source = await _make_source(db_session)
    document = KnowledgeDocument(
        source_id=source.id, title="Document rerun", specialty="vestibular",
        checksum="bf-4", doi="10.1000/bf4",
    )
    db_session.add(document)
    await db_session.flush()
    db_session.add(
        SourceProvenance(
            document_id=document.id, origin_source=OriginSource.EUROPE_PMC,
            acquisition_method=AcquisitionMethod.API_FETCH, acquired_at=datetime.now(timezone.utc),
        )
    )
    await db_session.commit()

    await backfill_metadata_provenance(dry_run=False)
    await backfill_metadata_provenance(dry_run=False)

    rows = (
        await db_session.execute(
            select(DocumentMetadataProvenance).where(
                DocumentMetadataProvenance.document_id == document.id,
                DocumentMetadataProvenance.field_name == "doi",
            )
        )
    ).scalars().all()
    assert len(rows) == 1
