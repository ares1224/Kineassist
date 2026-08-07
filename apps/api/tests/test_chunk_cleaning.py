"""Tests d'intégration pour app.knowledge.audit_chunks / clean_chunks.

Les chunks sont créés sans embedding réel (`embedding=None`, colonne
nullable) pour ne pas dépendre de l'API Voyage AI dans ces tests.
"""

import uuid

from sqlalchemy import select

from app.knowledge.audit_chunks import audit_chunks
from app.knowledge.clean_chunks import clean_chunks
from app.models.knowledge import DocumentStatus, KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.models.sources import CitationRecord


async def _make_source(db) -> KnowledgeSource:
    source = KnowledgeSource(name="Test Source Chunks", organization_type="test")
    db.add(source)
    await db.flush()
    return source


async def _make_document(db, *, title: str, checksum: str) -> KnowledgeDocument:
    source = await _make_source(db)
    document = KnowledgeDocument(
        source_id=source.id, title=title, specialty="vestibular", checksum=checksum,
        status=DocumentStatus.VALIDATED,
    )
    db.add(document)
    await db.flush()
    return document


def _chunk(document_id, content: str, index: int) -> KnowledgeChunk:
    return KnowledgeChunk(document_id=document_id, chunk_index=index, content=content, token_count=len(content.split()))


async def test_audit_detects_exact_duplicate_within_same_document(db_session):
    document = await _make_document(db_session, title="Doc avec doublon exact", checksum="cc-1")
    content = (
        "La rééducation vestibulaire active précoce est recommandée après une névrite "
        "vestibulaire, associant stabilisation du regard et exercices d'équilibre progressifs."
    )
    db_session.add_all([_chunk(document.id, content, 0), _chunk(document.id, content, 1)])
    await db_session.commit()

    report = await audit_chunks("vestibular")
    assert report.exact_duplicates >= 1


async def test_audit_does_not_flag_different_legitimate_chunks_as_duplicates(db_session):
    document = await _make_document(db_session, title="Doc contenu varié", checksum="cc-2")
    db_session.add_all([
        _chunk(document.id, "La rééducation vestibulaire active précoce est recommandée après une névrite.", 0),
        _chunk(document.id, "Le VPPB du canal postérieur se traite par la manœuvre d'Epley en première intention.", 1),
    ])
    await db_session.commit()

    report = await audit_chunks("vestibular")
    assert report.exact_duplicates == 0


async def test_audit_detects_near_duplicate_with_whitespace_case_difference(db_session):
    document = await _make_document(db_session, title="Doc quasi-doublon", checksum="cc-3")
    db_session.add_all([
        _chunk(document.id, "La rééducation vestibulaire active précoce est recommandée après une névrite.", 0),
        _chunk(document.id, "LA RÉÉDUCATION   VESTIBULAIRE ACTIVE précoce EST recommandée après une névrite!", 1),
    ])
    await db_session.commit()

    report = await audit_chunks("vestibular")
    assert report.near_duplicates >= 1


async def test_audit_detects_boilerplate_repeated_across_distinct_documents(db_session):
    boilerplate = "Journal of Neurologic Physical Therapy — Copyright 2022"
    for i in range(3):
        doc = await _make_document(db_session, title=f"Doc boilerplate {i}", checksum=f"cc-bp-{i}")
        db_session.add(_chunk(doc.id, boilerplate, 0))
    await db_session.commit()

    report = await audit_chunks("vestibular")
    assert report.likely_boilerplate >= 3


async def test_clean_chunks_dry_run_does_not_modify_anything(db_session):
    document = await _make_document(db_session, title="Doc dry-run", checksum="cc-4")
    content = "La rééducation vestibulaire active précoce est recommandée après une névrite vestibulaire."
    c1, c2 = _chunk(document.id, content, 0), _chunk(document.id, content, 1)
    db_session.add_all([c1, c2])
    await db_session.commit()

    await clean_chunks("vestibular", dry_run=True)

    await db_session.refresh(c1)
    await db_session.refresh(c2)
    assert c1.is_active is True
    assert c2.is_active is True
    assert c1.content_hash is None  # rien n'a été écrit, y compris les empreintes


async def test_clean_chunks_apply_disables_duplicate_but_keeps_first_occurrence(db_session):
    document = await _make_document(db_session, title="Doc apply", checksum="cc-5")
    content = "Le VPPB du canal postérieur se traite par la manœuvre d'Epley en première intention."
    c1, c2 = _chunk(document.id, content, 0), _chunk(document.id, content, 1)
    db_session.add_all([c1, c2])
    await db_session.commit()

    await clean_chunks("vestibular", dry_run=False)

    await db_session.refresh(c1)
    await db_session.refresh(c2)
    assert c1.is_active is True  # première occurrence conservée
    assert c2.is_active is False  # doublon désactivé
    assert c2.is_retrievable is False
    # Jamais de suppression physique.
    still_there = (
        await db_session.execute(select(KnowledgeChunk).where(KnowledgeChunk.id == c2.id))
    ).scalar_one_or_none()
    assert still_there is not None


async def test_clean_chunks_never_disables_a_chunk_cited_by_historical_message(db_session):
    document = await _make_document(db_session, title="Doc avec citation historique", checksum="cc-6")
    boilerplate = "Copyright © 2020 — All rights reserved."
    for i in range(3):
        doc = await _make_document(db_session, title=f"Doc bp cité {i}", checksum=f"cc-cited-{i}")
        chunk = _chunk(doc.id, boilerplate, 0)
        db_session.add(chunk)
        if i == 0:
            cited_chunk = chunk
    await db_session.flush()

    db_session.add(
        CitationRecord(
            message_id=uuid.uuid4(), conversation_id=uuid.uuid4(),
            document_id=cited_chunk.document_id, chunk_id=cited_chunk.id, citation_ref=1,
        )
    )
    await db_session.commit()

    await clean_chunks("vestibular", dry_run=False)

    await db_session.refresh(cited_chunk)
    assert cited_chunk.is_active is True  # conservé malgré la détection, car cité historiquement


async def test_clean_chunks_backfills_hashes_and_quality_score(db_session):
    document = await _make_document(db_session, title="Doc backfill hash", checksum="cc-7")
    chunk = _chunk(
        document.id,
        "La rééducation vestibulaire active précoce est recommandée après une hypofonction unilatérale.",
        0,
    )
    db_session.add(chunk)
    await db_session.commit()

    await clean_chunks("vestibular", dry_run=False)

    await db_session.refresh(chunk)
    assert chunk.content_hash is not None
    assert chunk.normalized_content_hash is not None
    assert chunk.chunk_quality_score is not None
