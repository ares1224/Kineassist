"""Tests d'intégration : CLI d'acquisition (sections 27, 28, 31) — nécessite
PostgreSQL (voir conftest.py, skip sinon). Les clients réseau (PubMed,
Europe PMC) sont monkeypatchés : aucun appel réseau réel dans cette suite.
"""

from datetime import date

from sqlalchemy import select

import app.source_acquisition.run as run_module
from app.models.acquisition import AcquisitionRun, AcquisitionRunStatus
from app.models.knowledge import DocumentStatus, KnowledgeDocument
from app.models.sources import ExternalReference, ExternalReferenceType
from app.source_acquisition.query_catalog.models import QueryCatalogEntry
from app.sources.europe_pmc.models import EuropePmcArticle
from app.sources.pubmed.models import PubMedArticle

_VESTIBULAR_QUERY = QueryCatalogEntry(
    id="test_vestibular_uvh",
    title="Test",
    specialty="vestibular",
    objective="Test",
    query="unilateral vestibular hypofunction rehabilitation",
    databases=["pubmed", "europe_pmc"],
    priority=1,
)

_PUBMED_ARTICLE = PubMedArticle(
    pmid="11111111",
    title="Vestibular rehabilitation for unilateral vestibular hypofunction: a systematic review",
    abstract="Patients with unilateral vestibular hypofunction benefit from gaze stabilization exercises.",
    authors=["Jane Doe"],
    journal="Journal of Vestibular Research",
    publication_year=2022,
    publication_date=date(2022, 1, 1),
    publication_types=["Journal Article", "Systematic Review"],
    doi="10.1000/vestib.001",
    language="en",
    mesh_terms=["Vestibular Diseases"],
    is_retracted=False,
    pubmed_url="https://pubmed.ncbi.nlm.nih.gov/11111111/",
)

_EUROPE_PMC_ARTICLE_DUPLICATE = EuropePmcArticle(
    source_id="11111111",
    pmid="11111111",  # même PMID que l'article PubMed ci-dessus : doit être détecté comme doublon
    doi="10.1000/vestib.001",
    title="Vestibular rehabilitation for unilateral vestibular hypofunction: a systematic review",
    abstract="Patients with unilateral vestibular hypofunction benefit from gaze stabilization exercises.",
    authors=["Jane Doe"],
    journal="Journal of Vestibular Research",
    publication_year=2022,
    publication_types=["Journal Article", "Systematic Review"],
    is_open_access=True,
    europepmc_url="https://europepmc.org/article/MED/11111111",
)


async def test_run_query_pubmed_creates_vestibular_priority_candidate(db_session, monkeypatch):
    async def fake_search_and_fetch(self, query, retmax=20):
        return [_PUBMED_ARTICLE]

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)

    assert summary.candidates_created == 1
    assert summary.duplicates_found == 0

    doc = (
        await db_session.execute(select(KnowledgeDocument).where(KnowledgeDocument.pmid == "11111111"))
    ).scalar_one()
    assert doc.status == DocumentStatus.CLINICAL_REVIEW  # candidat, jamais validé automatiquement
    assert doc.vestibular_priority is True
    assert doc.subspecialty == "uvh"

    run = (
        await db_session.execute(
            select(AcquisitionRun).where(AcquisitionRun.query_id == "test_vestibular_uvh")
        )
    ).scalar_one()
    assert run.status == AcquisitionRunStatus.COMPLETED
    assert run.candidates_created == 1


async def test_run_query_europe_pmc_dedupes_against_pubmed_candidate(db_session, monkeypatch):
    """Le même article retrouvé via PubMed puis Europe PMC ne doit pas
    créer un second document (section 18) — seulement une référence
    externe supplémentaire sur le document existant."""
    async def fake_pubmed_search(self, query, retmax=20):
        return [_PUBMED_ARTICLE]

    async def fake_europe_pmc_search(self, query, max_results=20):
        return [_EUROPE_PMC_ARTICLE_DUPLICATE]

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_pubmed_search)
    monkeypatch.setattr(run_module.EuropePmcClient, "search_and_fetch", fake_europe_pmc_search)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)
    await run_module.run_query_europe_pmc(db_session, _VESTIBULAR_QUERY, 20, summary)

    assert summary.candidates_created == 1
    assert summary.duplicates_found == 1

    all_docs = (await db_session.execute(select(KnowledgeDocument))).scalars().all()
    assert len(all_docs) == 1

    refs = (
        await db_session.execute(
            select(ExternalReference).where(ExternalReference.document_id == all_docs[0].id)
        )
    ).scalars().all()
    ref_types = {r.source_type for r in refs}
    assert ExternalReferenceType.PUBMED in ref_types
    assert ExternalReferenceType.EUROPE_PMC in ref_types


async def test_completed_run_starts_a_new_row_on_next_campaign(db_session, monkeypatch):
    """Une exécution terminée avec succès (`completed`) ne doit pas être
    réutilisée pour la campagne suivante (planification hebdomadaire,
    section 27) : chaque campagne complète garde sa propre trace."""
    async def fake_search_and_fetch(self, query, retmax=20):
        return [_PUBMED_ARTICLE]

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)

    runs = (
        await db_session.execute(
            select(AcquisitionRun).where(AcquisitionRun.query_id == "test_vestibular_uvh")
        )
    ).scalars().all()
    assert len(runs) == 2
    assert all(r.status == AcquisitionRunStatus.COMPLETED for r in runs)
    assert summary.candidates_created == 1  # 2e passage : le même PMID est un doublon
    assert summary.duplicates_found == 1


async def test_interrupted_run_is_resumed_not_duplicated(db_session):
    """Une exécution laissée `running`/`failed` (simulant une interruption
    — fermeture du terminal, crash, panne réseau) doit être reprise en
    conservant la même ligne, pas dupliquée (section 28)."""
    from datetime import datetime, timezone

    from app.source_acquisition.checkpoint import start_or_resume_run

    interrupted = AcquisitionRun(
        specialty="vestibular", query_id="test_vestibular_uvh", source="pubmed",
        status=AcquisitionRunStatus.FAILED, started_at=datetime.now(timezone.utc),
        candidates_created=3, error_message="Erreur réseau simulée",
    )
    db_session.add(interrupted)
    await db_session.commit()
    interrupted_id = interrupted.id

    resumed = await start_or_resume_run(
        db_session, specialty="vestibular", query_id="test_vestibular_uvh", source="pubmed"
    )

    assert resumed.id == interrupted_id
    assert resumed.status == AcquisitionRunStatus.RUNNING
    assert resumed.candidates_created == 3  # compteur conservé, pas remis à zéro
    assert resumed.error_message is None

    runs = (
        await db_session.execute(
            select(AcquisitionRun).where(AcquisitionRun.query_id == "test_vestibular_uvh")
        )
    ).scalars().all()
    assert len(runs) == 1


async def test_candidate_never_directly_validated_by_acquisition(db_session, monkeypatch):
    async def fake_search_and_fetch(self, query, retmax=20):
        return [_PUBMED_ARTICLE]

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)

    doc = (
        await db_session.execute(select(KnowledgeDocument).where(KnowledgeDocument.pmid == "11111111"))
    ).scalar_one()
    assert doc.status != DocumentStatus.VALIDATED
    assert doc.validated_by_user_id is None


async def test_run_query_pubmed_handles_long_publication_type_list(db_session, monkeypatch):
    """Régression : un vrai article PubMed peut lister de nombreux types de
    publication (ex. « Journal Article, Practice Guideline, Research
    Support, N.I.H., Extramural, Systematic Review »), dépassant largement
    ce qu'un jeu de données de démonstration laisse supposer."""
    long_types = [
        "Journal Article", "Practice Guideline", "Research Support, N.I.H., Extramural",
        "Research Support, Non-U.S. Gov't", "Systematic Review", "Review",
        "Multicenter Study", "Comparative Study", "Meta-Analysis",
    ]
    article = _PUBMED_ARTICLE.model_copy(
        update={"pmid": "55555555", "publication_types": long_types}
    )
    joined = ", ".join(long_types)
    assert len(joined) > 120  # confirme que ce cas dépasse bien l'ancienne limite de colonne

    async def fake_search_and_fetch(self, query, retmax=20):
        return [article]

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)

    assert summary.errors == []
    assert summary.candidates_created == 1

    doc = (
        await db_session.execute(select(KnowledgeDocument).where(KnowledgeDocument.pmid == "55555555"))
    ).scalar_one()
    assert doc.publication_type == joined


async def test_run_query_pubmed_recovers_from_ingestion_failure(db_session, monkeypatch):
    """Régression : une erreur sur un candidat (ex. contrainte base de
    données) ne doit ni faire planter tout le processus d'acquisition, ni
    laisser la session dans un état qui empêche toute opération suivante
    (`PendingRollbackError` si le `rollback()` après échec est oublié)."""
    async def fake_search_and_fetch(self, query, retmax=20):
        return [_PUBMED_ARTICLE]

    async def failing_ingest(*args, **kwargs):
        raise RuntimeError("échec simulé d'ingestion")

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)
    monkeypatch.setattr(run_module, "ingest_pubmed_article", failing_ingest)

    summary = run_module.AcquisitionSummary()
    await run_module.run_query_pubmed(db_session, _VESTIBULAR_QUERY, 20, summary)  # ne doit pas lever

    assert len(summary.errors) == 1
    assert "échec simulé d'ingestion" in summary.errors[0]

    run = (
        await db_session.execute(
            select(AcquisitionRun).where(AcquisitionRun.query_id == "test_vestibular_uvh")
        )
    ).scalar_one()
    assert run.status == AcquisitionRunStatus.FAILED

    # La session doit être réutilisable ensuite (rollback a bien été effectué).
    doc_count = (await db_session.execute(select(KnowledgeDocument))).scalars().all()
    assert doc_count == []  # rien n'a été créé, et la requête ci-dessus n'a pas levé d'exception
