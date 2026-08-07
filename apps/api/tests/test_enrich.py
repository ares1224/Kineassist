"""Tests pour la commande de renforcement ciblé (app.source_acquisition.enrich).

Les tests purs (tokenisation, correspondance thème -> requête) ne touchent
pas la base. Le test d'intégration nécessite PostgreSQL (voir conftest.py,
skip sinon) et monkeypatche les clients réseau, comme test_acquisition_run.py.
"""

from datetime import date

from app.source_acquisition.enrich import (
    _query_tokens,
    _topic_tokens,
    run_enrichment,
    select_queries_for_topics,
)
from app.source_acquisition.query_catalog.models import QueryCatalogEntry
from app.sources.pubmed.models import PubMedArticle


def test_topic_tokens_splits_on_underscore_and_drops_short_tokens():
    assert _topic_tokens("horizontal_bppv") == {"horizontal", "bppv"}
    assert _topic_tokens("uvh") == {"uvh"}  # 3 lettres : conservé (ex. "uvh", "bvh", "hit")
    assert _topic_tokens("a_b_bppv") == {"bppv"}  # tokens de 1-2 lettres écartés


def test_query_tokens_from_id_and_title():
    q = QueryCatalogEntry(
        id="bppv_horizontal_canal",
        title="VPPB du canal horizontal (latéral)",
        specialty="vestibular",
        objective="obj",
        query="horizontal canal BPPV",
    )
    tokens = _query_tokens(q)
    assert "horizontal" in tokens
    assert "bppv" in tokens
    assert "canal" in tokens


def test_select_queries_for_topics_matches_on_shared_tokens():
    queries = [
        QueryCatalogEntry(
            id="bppv_horizontal_canal", title="VPPB canal horizontal", specialty="vestibular",
            objective="o", query="q",
        ),
        QueryCatalogEntry(
            id="pppd_overview", title="PPPD recommandations", specialty="vestibular",
            objective="o", query="q",
        ),
    ]
    by_topic = select_queries_for_topics(queries, ["vppb_horizontal", "pppd", "unmatched_topic_xyz"])

    assert by_topic["vppb_horizontal"][0].id == "bppv_horizontal_canal"
    assert by_topic["pppd"][0].id == "pppd_overview"
    assert "unmatched_topic_xyz" not in by_topic


def test_select_queries_for_topics_can_map_one_query_to_several_topics():
    queries = [
        QueryCatalogEntry(
            id="vppb_overview", title="VPPB — recommandations générales", specialty="vestibular",
            objective="o", query="q",
        ),
    ]
    by_topic = select_queries_for_topics(queries, ["vppb_posterior", "vppb_horizontal"])
    assert by_topic["vppb_posterior"][0].id == "vppb_overview"
    assert by_topic["vppb_horizontal"][0].id == "vppb_overview"


def test_select_queries_for_topics_finds_no_match_when_no_shared_word():
    queries = [
        QueryCatalogEntry(
            id="cardiac_rehab_copd", title="Réadaptation cardiaque et BPCO", specialty="cardiorespiratoire",
            objective="o", query="q",
        ),
    ]
    by_topic = select_queries_for_topics(queries, ["vppb_posterior"])
    assert by_topic == {}


async def test_run_enrichment_gap_first_targets_weak_topics_only(db_session, monkeypatch):
    import app.source_acquisition.run as run_module

    async def fake_search_and_fetch(self, query, retmax=20):
        return [
            PubMedArticle(
                pmid="99999999",
                title="Presbyvestibulopathy rehabilitation outcomes: a systematic review",
                abstract="Older adults with presbyvestibulopathy benefit from vestibular rehabilitation.",
                authors=["A B"],
                journal="J Vestib Res",
                publication_year=2023,
                publication_date=date(2023, 1, 1),
                publication_types=["Journal Article", "Systematic Review"],
                doi="10.1000/presby.001",
                language="en",
                mesh_terms=[],
                is_retracted=False,
                pubmed_url="https://pubmed.ncbi.nlm.nih.gov/99999999/",
            )
        ]

    async def fake_aclose(self):
        return None

    monkeypatch.setattr(run_module.PubMedClient, "search_and_fetch", fake_search_and_fetch)
    monkeypatch.setattr(run_module.PubMedClient, "aclose", fake_aclose)

    def fake_load_all_queries(specialty=None):
        return [
            QueryCatalogEntry(
                id="presbyvestibulopathy_rehab",
                title="Presbyvestibulopathy rehabilitation",
                specialty="vestibular",
                objective="o",
                query="presbyvestibulopathy rehabilitation",
                databases=["pubmed"],
                priority=1,
            )
        ]

    monkeypatch.setattr(
        "app.source_acquisition.enrich.load_all_queries", fake_load_all_queries
    )

    report = await run_enrichment(
        "vestibular", topic=None, strategy="gap-first", max_per_query=5
    )

    assert "presbyvestibulopathy" in report.targeted_topics
    assert report.new_candidates == 1
    assert report.queries_executed == 1
