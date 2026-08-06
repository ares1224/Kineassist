from app.rag.fusion import (
    MockReranker,
    RetrievedChunk,
    reciprocal_rank_fusion,
    select_top_passages,
)


def _chunk(cid: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=cid, document_id="doc-1", document_title="Doc", content=content)


def test_rrf_favors_items_ranked_high_in_both_lists():
    lexical = ["a", "b", "c"]
    vector = ["b", "a", "c"]
    scores = reciprocal_rank_fusion(lexical, vector)
    assert scores["a"] > scores["c"]
    assert scores["b"] > scores["c"]


def test_reranker_scores_relevant_chunk_higher():
    chunks = [
        _chunk("1", "La rééducation de l'épaule après une tendinopathie de la coiffe des rotateurs."),
        _chunk("2", "Prise en charge du genou après une entorse du ligament croisé antérieur."),
    ]
    reranked = MockReranker().score("douleur épaule tendinopathie coiffe des rotateurs", chunks)
    assert reranked[0].chunk_id == "1"
    assert reranked[0].rerank_score > reranked[1].rerank_score


def test_select_top_passages_abstains_when_nothing_relevant():
    chunks = [_chunk("1", "contenu"), _chunk("2", "autre contenu")]
    for c in chunks:
        c.rerank_score = 0.01
    result = select_top_passages(chunks)
    assert result.abstain
    assert result.selected == []


def test_select_top_passages_returns_strong_candidates():
    chunks = [_chunk("1", "contenu"), _chunk("2", "autre contenu")]
    chunks[0].rerank_score = 0.5
    chunks[1].rerank_score = 0.05
    result = select_top_passages(chunks, min_rerank_score=0.12)
    assert not result.abstain
    assert [c.chunk_id for c in result.selected] == ["1"]
