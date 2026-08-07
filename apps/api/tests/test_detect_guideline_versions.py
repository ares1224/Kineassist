"""Tests pour app.knowledge.detect_guideline_versions."""

from datetime import date

from sqlalchemy import select

from app.knowledge.detect_guideline_versions import _evaluate_pair, detect_guideline_versions
from app.models.knowledge import DocumentStatus, GuidelineRelationConfidence, KnowledgeDocument, KnowledgeSource


async def _make_source(db, name: str = "Bárány Society") -> KnowledgeSource:
    source = KnowledgeSource(name=name, organization_type="learned_society")
    db.add(source)
    await db.flush()
    return source


def _doc(source_id, title, *, checksum, study_design="Clinical Practice Guideline",
         publication_date=None, subspecialty=None, pathology=None, status=DocumentStatus.VALIDATED) -> KnowledgeDocument:
    return KnowledgeDocument(
        source_id=source_id, title=title, specialty="vestibular", checksum=checksum,
        study_design=study_design, publication_date=publication_date, subspecialty=subspecialty,
        pathology=pathology, status=status,
    )


def test_evaluate_pair_confirms_same_org_update_keyword_and_recent_year():
    import uuid
    source_id = uuid.uuid4()
    old = _doc(source_id, "Peripheral Vestibular Hypofunction Clinical Practice Guideline",
               checksum="a", publication_date=date(2016, 1, 1), subspecialty="uvh")
    old.id = uuid.uuid4()
    new = _doc(source_id, "Updated Peripheral Vestibular Hypofunction Clinical Practice Guideline",
               checksum="b", publication_date=date(2022, 1, 1), subspecialty="uvh")
    new.id = uuid.uuid4()

    candidate = _evaluate_pair(old, new)
    assert candidate is not None
    assert candidate.confidence == GuidelineRelationConfidence.CONFIRMED
    assert candidate.older_id == old.id
    assert candidate.newer_id == new.id


def test_evaluate_pair_rejects_unrelated_guidelines_with_low_title_overlap():
    import uuid
    source_id = uuid.uuid4()
    a = _doc(source_id, "BPPV posterior canal repositioning guideline",
             checksum="c", publication_date=date(2018, 1, 1))
    a.id = uuid.uuid4()
    b = _doc(uuid.uuid4(), "Pulmonary rehabilitation exercise prescription consensus",
             checksum="d", publication_date=date(2021, 1, 1))
    b.id = uuid.uuid4()

    assert _evaluate_pair(a, b) is None


def test_evaluate_pair_does_not_decide_on_title_similarity_alone():
    """Section 7 : jamais de relation sur la seule similarité de titre —
    même avec un fort recouvrement de mots, sans organisme commun ni thème
    ni mot-clé de mise à jour ni année plus récente exploitable, la
    relation reste au mieux MANUAL_REVIEW, jamais CONFIRMED.
    """
    import uuid
    a = _doc(uuid.uuid4(), "Vestibular Rehabilitation Clinical Practice Guideline",
             checksum="e", publication_date=date(2020, 1, 1))
    a.id = uuid.uuid4()
    b = _doc(uuid.uuid4(), "Vestibular Rehabilitation Clinical Practice Guideline (regional adaptation)",
             checksum="f", publication_date=date(2021, 1, 1))
    b.id = uuid.uuid4()

    candidate = _evaluate_pair(a, b)
    if candidate is not None:
        assert candidate.confidence != GuidelineRelationConfidence.CONFIRMED


def test_evaluate_pair_returns_none_when_dates_equal_or_unknown():
    import uuid
    source_id = uuid.uuid4()
    a = _doc(source_id, "BPPV Clinical Practice Guideline", checksum="g", publication_date=date(2020, 1, 1))
    a.id = uuid.uuid4()
    b = _doc(source_id, "BPPV Clinical Practice Guideline", checksum="h", publication_date=date(2020, 1, 1))
    b.id = uuid.uuid4()
    assert _evaluate_pair(a, b) is None

    c = _doc(source_id, "BPPV Clinical Practice Guideline", checksum="i", publication_date=None)
    c.id = uuid.uuid4()
    d = _doc(source_id, "BPPV Clinical Practice Guideline", checksum="j", publication_date=None)
    d.id = uuid.uuid4()
    assert _evaluate_pair(c, d) is None


async def test_detect_guideline_versions_applies_confirmed_and_preserves_old_version(db_session):
    source = await _make_source(db_session)
    old = _doc(
        source.id, "Peripheral Vestibular Hypofunction Clinical Practice Guideline",
        checksum="k1", publication_date=date(2016, 3, 1), subspecialty="uvh",
    )
    new = _doc(
        source.id, "Updated Peripheral Vestibular Hypofunction Clinical Practice Guideline",
        checksum="k2", publication_date=date(2022, 6, 1), subspecialty="uvh",
    )
    db_session.add_all([old, new])
    await db_session.commit()

    report = await detect_guideline_versions("vestibular", dry_run=False)
    assert len(report.confirmed) >= 1

    await db_session.refresh(old)
    await db_session.refresh(new)
    assert old.is_current is False
    assert old.superseded_by_id == new.id
    assert new.is_current is True
    assert new.supersedes_document_id == old.id
    assert new.guideline_family_id is not None
    assert old.guideline_family_id == new.guideline_family_id
    # L'ancienne version reste en base, jamais supprimée (section 9).
    still_there = (
        await db_session.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == old.id))
    ).scalar_one_or_none()
    assert still_there is not None


async def test_detect_guideline_versions_dry_run_does_not_modify_documents(db_session):
    source = await _make_source(db_session)
    old = _doc(
        source.id, "PPPD Clinical Practice Guideline", checksum="l1",
        publication_date=date(2017, 1, 1), subspecialty="pppd",
    )
    new = _doc(
        source.id, "Updated PPPD Clinical Practice Guideline", checksum="l2",
        publication_date=date(2023, 1, 1), subspecialty="pppd",
    )
    db_session.add_all([old, new])
    await db_session.commit()

    report = await detect_guideline_versions("vestibular", dry_run=True)
    assert len(report.confirmed) >= 1

    await db_session.refresh(old)
    await db_session.refresh(new)
    assert old.is_current is True  # rien n'a été écrit
    assert new.supersedes_document_id is None
