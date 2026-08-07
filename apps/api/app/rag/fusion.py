"""Fusion des résultats de recherche hybride, reranking et sélection (section 9).

Combine recherche lexicale et recherche vectorielle par Reciprocal Rank
Fusion (RRF), puis applique un reranker (abstraction pluggable, mock par
défaut) pour ne conserver qu'un petit nombre de passages fortement
pertinents, conformément à la règle « ne pas transmettre au LLM une
quantité excessive de contexte ».
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_STOPWORDS_FR = {
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "à", "au", "aux",
    "est", "sont", "que", "qui", "pour", "dans", "sur", "par", "avec", "sans", "ou",
    "se", "ce", "ces", "son", "sa", "ses", "d", "l", "s", "on", "il", "elle", "être",
    "avoir", "plus", "moins", "peut", "peuvent", "cette", "ces", "leur", "leurs",
}

_WORD_RE = re.compile(r"[a-zàâçéèêëîïôûùüÿñæœ]+", re.IGNORECASE)


def significant_words(text: str) -> set[str]:
    words = {w.lower() for w in _WORD_RE.findall(text)}
    return {w for w in words if w not in _STOPWORDS_FR and len(w) > 2}


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    content: str
    section_title: str | None = None
    page_number: int | None = None
    organization: str | None = None
    year: int | None = None
    official_url: str | None = None
    lexical_rank: int | None = None
    vector_rank: int | None = None
    lexical_score: float = 0.0
    vector_score: float = 0.0
    fused_score: float = 0.0
    rerank_score: float = 0.0
    metadata: dict = field(default_factory=dict)


def reciprocal_rank_fusion(
    lexical_ranked_ids: list[str],
    vector_ranked_ids: list[str],
    k: int = 60,
) -> dict[str, float]:
    """Retourne un score fusionné par identifiant de chunk (plus haut = meilleur)."""
    scores: dict[str, float] = {}
    for rank, chunk_id in enumerate(lexical_ranked_ids):
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank + 1)
    for rank, chunk_id in enumerate(vector_ranked_ids):
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank + 1)
    return scores


class Reranker:
    def score(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        raise NotImplementedError


class MockReranker(Reranker):
    """Reranker déterministe combinant similarité vectorielle et recouvrement
    lexical (score de Jaccard pondéré).

    On retient le meilleur des deux signaux plutôt qu'une moyenne : un
    passage peut être pertinent soit par forte similarité sémantique
    (`chunk.vector_score`, déjà calculée par `hybrid_search` avec le
    fournisseur d'embeddings configuré — avec un fournisseur réel comme
    Voyage, capture le lien entre une requête en français et un passage en
    anglais, ce qu'un recouvrement de mots ne peut pas faire), soit par forte
    correspondance lexicale exacte (terminologie partagée), sans que l'un
    doive être dilué par la faiblesse de l'autre. Un chunk sans embedding
    (candidat trouvé uniquement par recherche lexicale, ou fournisseur mock)
    retombe naturellement sur le seul signal lexical.

    Toujours identifié comme mock au sens où ce n'est pas un vrai
    cross-encoder (ex: bge-reranker, Cohere Rerank) : à remplacer si un
    besoin de précision supérieure se fait sentir, en implémentant
    `Reranker`.
    """

    def score(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        query_words = significant_words(query)
        for chunk in chunks:
            chunk_words = significant_words(chunk.content)
            if query_words and chunk_words:
                overlap = query_words & chunk_words
                jaccard = len(overlap) / len(query_words | chunk_words)
                coverage = len(overlap) / len(query_words)
                lexical_component = 0.4 * jaccard + 0.6 * coverage
            else:
                lexical_component = 0.0
            chunk.rerank_score = round(max(0.7 * chunk.vector_score, lexical_component), 4)
        return sorted(chunks, key=lambda c: c.rerank_score, reverse=True)


def get_reranker() -> Reranker:
    return MockReranker()


@dataclass
class SelectionResult:
    selected: list[RetrievedChunk]
    abstain: bool
    reason: str | None = None


def select_top_passages(
    reranked_chunks: list[RetrievedChunk],
    max_passages: int = 3,
    min_rerank_score: float = 0.25,
) -> SelectionResult:
    """Sélectionne les passages à transmettre au LLM, ou décide l'abstention.

    L'abstention est préférée à une réponse spéculative (section 11) :
    si aucun passage ne franchit le seuil minimal de pertinence, on abstient.

    `max_passages=3` (pas 5-10) : chaque chunk vise 500-900 tokens
    (app/rag/chunking.py) et le prompt système à lui seul en occupe déjà
    ~1700 — au-delà de 3 passages, le budget de tokens/minute du palier
    Groq "on_demand" configuré (8000 TPM, voir settings.groq_*) est
    régulièrement dépassé en usage réel. La qualité du reranking prime sur
    la quantité (section 21) : ajuster à la hausse uniquement après
    vérification du palier Groq réellement disponible.
    """
    strong = [c for c in reranked_chunks if c.rerank_score >= min_rerank_score]
    if not strong:
        return SelectionResult(selected=[], abstain=True, reason="no_relevant_passage")
    return SelectionResult(selected=strong[:max_passages], abstain=False)
