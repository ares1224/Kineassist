"""Tests d'intégration : vérification périodique des rétractations et mises
à jour (sections 12, 19, 27) — nécessite PostgreSQL (voir conftest.py, skip
sinon). Le client PubMed est monkeypatché : aucun appel réseau réel."""

from datetime import date

from sqlalchemy import select

import app.source_acquisition.check_retractions as retractions_module
import app.source_acquisition.check_updates as updates_module
from app.models.knowledge import DocumentStatus, KnowledgeDocument, KnowledgeSource
from app.models.sources import DocumentRetraction
from app.sources.pubmed.models import PubMedArticle


async def _make_document(db, *, pmid: str, title: str, is_retracted: bool = False) -> KnowledgeDocument:
    source = KnowledgeSource(name="PubMed/NCBI", organization_type="bibliographic_database")
    db.add(source)
    await db.flush()
    document = KnowledgeDocument(
        source_id=source.id, title=title, specialty="vestibular", checksum="c",
        status=DocumentStatus.VALIDATED, pmid=pmid, is_retracted=is_retracted,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return document


def _article(pmid: str, title: str, *, is_retracted: bool = False, retraction_pmid: str | None = None) -> PubMedArticle:
    return PubMedArticle(
        pmid=pmid, title=title, publication_date=date(2022, 1, 1), publication_year=2022,
        is_retracted=is_retracted, retraction_pmid=retraction_pmid,
        pubmed_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    )


async def test_check_retractions_detects_newly_retracted_document(db_session, monkeypatch):
    doc = await _make_document(db_session, pmid="11111111", title="Étude X", is_retracted=False)

    async def fake_fetch_articles(self, pmids):
        return [_article("11111111", "Étude X", is_retracted=True, retraction_pmid="99999999")]

    monkeypatch.setattr(retractions_module.PubMedClient, "fetch_articles", fake_fetch_articles)

    checked, newly_retracted = await retractions_module.check_retractions()
    assert checked == 1
    assert newly_retracted == 1

    await db_session.refresh(doc)
    assert doc.is_retracted is True

    retraction_rows = (
        await db_session.execute(select(DocumentRetraction).where(DocumentRetraction.document_id == doc.id))
    ).scalars().all()
    assert len(retraction_rows) == 1
    assert retraction_rows[0].source_of_detection == "pubmed_check_retractions"


async def test_check_retractions_leaves_non_retracted_document_untouched(db_session, monkeypatch):
    doc = await _make_document(db_session, pmid="22222222", title="Étude Y", is_retracted=False)

    async def fake_fetch_articles(self, pmids):
        return [_article("22222222", "Étude Y", is_retracted=False)]

    monkeypatch.setattr(retractions_module.PubMedClient, "fetch_articles", fake_fetch_articles)

    checked, newly_retracted = await retractions_module.check_retractions()
    assert checked == 1
    assert newly_retracted == 0

    await db_session.refresh(doc)
    assert doc.is_retracted is False


async def test_check_updates_flags_title_drift(db_session, monkeypatch):
    doc = await _make_document(db_session, pmid="33333333", title="Ancien titre")

    async def fake_fetch_articles(self, pmids):
        return [_article("33333333", "Nouveau titre corrigé")]

    monkeypatch.setattr(updates_module.PubMedClient, "fetch_articles", fake_fetch_articles)

    checked, flagged = await updates_module.check_updates()
    assert checked == 1
    assert flagged == 1

    await db_session.refresh(doc)
    assert doc.update_available is True
    assert doc.original_title == "Ancien titre"
    assert doc.title == "Ancien titre"  # le contenu indexé n'est jamais modifié automatiquement


async def test_check_updates_does_not_flag_unchanged_title(db_session, monkeypatch):
    doc = await _make_document(db_session, pmid="44444444", title="Titre stable")

    async def fake_fetch_articles(self, pmids):
        return [_article("44444444", "Titre stable")]

    monkeypatch.setattr(updates_module.PubMedClient, "fetch_articles", fake_fetch_articles)

    checked, flagged = await updates_module.check_updates()
    assert checked == 1
    assert flagged == 0

    await db_session.refresh(doc)
    assert doc.update_available is False
