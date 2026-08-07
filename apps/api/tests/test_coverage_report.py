"""Tests d'intégration : rapport de couverture documentaire (sections
23/30/39) — nécessite PostgreSQL (voir conftest.py, skip sinon)."""

from app.models.knowledge import DocumentStatus, KnowledgeDocument, KnowledgeSource
from app.source_acquisition.coverage import compute_coverage


async def _make_source(db) -> KnowledgeSource:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db.add(source)
    await db.flush()
    return source


async def test_coverage_counts_validated_candidate_and_retracted_separately(db_session):
    source = await _make_source(db_session)
    db_session.add_all([
        KnowledgeDocument(
            source_id=source.id, title="Guideline VPPB validée", specialty="vestibular",
            subspecialty="vppb_posterior", checksum="c1", status=DocumentStatus.VALIDATED,
            study_design="Clinical Practice Guideline",
        ),
        KnowledgeDocument(
            source_id=source.id, title="Candidat VPPB non validé", specialty="vestibular",
            subspecialty="vppb_posterior", checksum="c2", status=DocumentStatus.CLINICAL_REVIEW,
        ),
        KnowledgeDocument(
            source_id=source.id, title="Étude rétractée VPPB", specialty="vestibular",
            subspecialty="vppb_posterior", checksum="c3", status=DocumentStatus.VALIDATED,
            is_retracted=True,
        ),
    ])
    await db_session.commit()

    topics = await compute_coverage("vestibular")
    vppb = next(t for t in topics if t.topic_id == "vppb_posterior")

    assert vppb.validated_count == 1  # la rétractée ne compte pas comme validée utilisable
    assert vppb.candidate_count == 1
    assert vppb.retracted_count == 1


async def test_coverage_score_respects_topic_target():
    from app.source_acquisition.coverage import TopicCoverage

    coverage = TopicCoverage(topic_id="vppb_posterior", validated_count=3)  # cible = 6
    assert coverage.coverage_score == 50

    full_coverage = TopicCoverage(topic_id="vppb_posterior", validated_count=100)
    assert full_coverage.coverage_score == 100  # jamais > 100 %


async def test_coverage_buckets_by_evidence_type(db_session):
    source = await _make_source(db_session)
    db_session.add_all([
        KnowledgeDocument(
            source_id=source.id, title="RCT hypofonction", specialty="vestibular",
            subspecialty="uvh", checksum="c4", status=DocumentStatus.VALIDATED,
            study_design="Essai contrôlé randomisé", publication_type="Randomized Controlled Trial",
        ),
        KnowledgeDocument(
            source_id=source.id, title="Guideline hypofonction", specialty="vestibular",
            subspecialty="uvh", checksum="c5", status=DocumentStatus.VALIDATED,
            study_design="Clinical Practice Guideline",
        ),
    ])
    await db_session.commit()

    topics = await compute_coverage("vestibular")
    uvh = next(t for t in topics if t.topic_id == "uvh")

    assert uvh.by_evidence_type.get("rct") == 1
    assert uvh.by_evidence_type.get("guidelines") == 1


async def test_coverage_tracks_newest_publication_year(db_session):
    from datetime import date

    source = await _make_source(db_session)
    db_session.add_all([
        KnowledgeDocument(
            source_id=source.id, title="Étude 2019", specialty="vestibular",
            subspecialty="pppd", checksum="c6", status=DocumentStatus.VALIDATED,
            publication_date=date(2019, 1, 1),
        ),
        KnowledgeDocument(
            source_id=source.id, title="Étude 2023", specialty="vestibular",
            subspecialty="pppd", checksum="c7", status=DocumentStatus.VALIDATED,
            publication_date=date(2023, 6, 1),
        ),
    ])
    await db_session.commit()

    topics = await compute_coverage("vestibular")
    pppd = next(t for t in topics if t.topic_id == "pppd")
    assert pppd.newest_year == 2023


async def test_coverage_excludes_other_specialties(db_session):
    source = await _make_source(db_session)
    db_session.add(
        KnowledgeDocument(
            source_id=source.id, title="Étude musculosquelettique", specialty="musculoskeletal",
            subspecialty="knee", checksum="c8", status=DocumentStatus.VALIDATED,
        )
    )
    await db_session.commit()

    topics = await compute_coverage("vestibular")
    assert not any(t.topic_id == "knee" for t in topics)
