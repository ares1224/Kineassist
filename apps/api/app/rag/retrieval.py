"""Recherche hybride (lexicale + vectorielle) avec filtrage par métadonnées,
fusion RRF et reranking (section 9).

Ce module dépend de la base de données (PostgreSQL + pgvector + pg_trgm) et
n'est donc pas couvert par les tests unitaires purs du dépôt ; il est conçu
pour être exercé par les tests d'intégration une fois l'environnement Docker
disponible (voir README, section Tests).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import (
    USABLE_IN_RETRIEVAL_STATUSES,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
)
from app.rag.embeddings import get_embedding_provider
from app.rag.fusion import RetrievedChunk, reciprocal_rank_fusion


def _apply_eligibility_filters(stmt):
    """Un document n'est utilisable en génération que si : validé (ou
    indexé), non rétracté, actif (section 36/40 du cahier des charges), et
    — pour une guideline remplacée par une version plus récente confirmée —
    la version courante (section 10 du cahier des charges « versioning » :
    le RAG clinique par défaut ne doit pas s'appuyer sur une ancienne
    guideline quand une version actuelle existe ; l'ancienne reste en base
    pour l'historique/l'audit, simplement hors de ce filtre). Un chunk
    individuel désactivé (`is_active`/`is_retrievable=False`, ex. header/
    footer répétitif ou doublon, section 20/23) est également exclu, sans
    jamais être supprimé — les citations historiques restent valides.
    Ce filtre est non contournable, appliqué à chaque requête de recherche.
    """
    return stmt.where(
        KnowledgeDocument.status.in_(USABLE_IN_RETRIEVAL_STATUSES),
        KnowledgeDocument.is_retracted.is_(False),
        KnowledgeDocument.is_active.is_(True),
        KnowledgeDocument.is_current.is_(True),
        KnowledgeChunk.is_active.is_(True),
        KnowledgeChunk.is_retrievable.is_(True),
    )


def build_retrieval_query(
    history: list[tuple[str, str]], new_message: str, max_context_messages: int = 4
) -> str:
    """Étend la requête de recherche avec le contexte conversationnel récent
    (sections 6/7/18) : un message de suivi bref (« quelle rééducation ? »)
    ne contient souvent aucun mot-clé clinique par lui-même — sans contexte,
    la recherche hybride ne retrouve rien de pertinent alors que la question
    est claire une fois la conversation prise dans son ensemble.

    Fenêtre bornée aux derniers échanges plutôt que tout l'historique : le
    sujet peut avoir changé en cours de conversation, et un historique long
    diluerait le signal du nouveau message (section 18 : ne pas réutiliser
    aveuglément les résultats/le contexte de la toute première question).
    `history` est toujours déjà anonymisé (contenu tel que persisté), ce
    texte ne quitte jamais le pipeline serveur.
    """
    recent = history[-max_context_messages:]
    context_text = " ".join(content for _role, content in recent if content)
    if not context_text:
        return new_message
    return f"{context_text} {new_message}"


async def hybrid_search(
    db: AsyncSession,
    query: str,
    specialty: str | None = None,
    candidate_k: int = 20,
) -> list[RetrievedChunk]:
    lexical_stmt = (
        select(
            KnowledgeChunk.id,
            func.similarity(KnowledgeChunk.content, query).label("score"),
        )
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
    )
    lexical_stmt = _apply_eligibility_filters(lexical_stmt)
    if specialty:
        lexical_stmt = lexical_stmt.where(KnowledgeDocument.specialty == specialty)
    lexical_stmt = lexical_stmt.order_by(func.similarity(KnowledgeChunk.content, query).desc()).limit(
        candidate_k
    )
    lexical_rows = (await db.execute(lexical_stmt)).all()
    lexical_scores = {str(row.id): float(row.score) for row in lexical_rows}
    lexical_ranked_ids = [str(row.id) for row in lexical_rows]

    embedder = get_embedding_provider()
    [query_vector] = await embedder.embed([query], input_type="query")

    vector_stmt = (
        select(
            KnowledgeChunk.id,
            KnowledgeChunk.embedding.cosine_distance(query_vector).label("distance"),
        )
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeChunk.embedding.is_not(None))
    )
    vector_stmt = _apply_eligibility_filters(vector_stmt)
    if specialty:
        vector_stmt = vector_stmt.where(KnowledgeDocument.specialty == specialty)
    vector_stmt = vector_stmt.order_by(KnowledgeChunk.embedding.cosine_distance(query_vector)).limit(
        candidate_k
    )
    vector_rows = (await db.execute(vector_stmt)).all()
    vector_scores = {str(row.id): 1.0 - float(row.distance) for row in vector_rows}
    vector_ranked_ids = [str(row.id) for row in vector_rows]

    fused_scores = reciprocal_rank_fusion(lexical_ranked_ids, vector_ranked_ids)
    if not fused_scores:
        return []

    candidate_ids = list(fused_scores.keys())
    detail_stmt = (
        select(KnowledgeChunk, KnowledgeDocument, KnowledgeSource)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeSource, KnowledgeDocument.source_id == KnowledgeSource.id)
        .where(KnowledgeChunk.id.in_(candidate_ids))
    )
    rows = (await db.execute(detail_stmt)).all()

    candidates: list[RetrievedChunk] = []
    for chunk, document, source in rows:
        cid = str(chunk.id)
        candidates.append(
            RetrievedChunk(
                chunk_id=cid,
                document_id=str(document.id),
                document_title=document.title,
                content=chunk.content,
                section_title=chunk.section_title,
                page_number=chunk.page_number,
                organization=source.name,
                year=document.publication_date.year if document.publication_date else None,
                official_url=document.official_url,
                lexical_score=lexical_scores.get(cid, 0.0),
                vector_score=vector_scores.get(cid, 0.0),
                fused_score=fused_scores.get(cid, 0.0),
                metadata={
                    "evidence_level": document.evidence_level.value,
                    "specialty": document.specialty,
                    "population": document.population,
                    "territory": document.territory,
                },
            )
        )

    candidates.sort(key=lambda c: c.fused_score, reverse=True)
    # Le reranking et la sélection finale sont effectués par
    # `app.rag.pipeline.prepare_context`, qui orchestre l'étape complète
    # fusion -> reranking -> sélection/abstention (section 9).
    return candidates
