import json
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.logging import log_event
from app.db.base import get_db
from app.models.conversation import Conversation
from app.models.events import RetrievalEvent, SafetyEvent
from app.models.events import SafetyCategory as EventSafetyCategory
from app.models.message import DocumentationLevel as DBDocumentationLevel
from app.models.message import Message, MessageRole
from app.models.sources import CitationRecord, ClaimVerification
from app.models.user import User
from app.pii.detector import anonymize
from app.rag.fusion import get_reranker, select_top_passages
from app.rag.llm_provider import get_llm_provider
from app.rag.pipeline import (
    ABSTENTION_MESSAGE,
    FinalizedAnswer,
    build_safety_response,
    finalize_answer,
)
from app.rag.prompt_builder import build_user_prompt
from app.rag.retrieval import build_retrieval_query, hybrid_search
from app.rag.specialty import detect_specialty
from app.rag.system_prompt import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from app.safety.red_flags import screen_text
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationRename,
    MessageCreate,
    MessageOut,
    PIIPreviewMatch,
    PIIPreviewRequest,
    PIIPreviewResponse,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])

KNOWLEDGE_BASE_VERSION = "v1"


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = Conversation(user_id=user.id, title=payload.title or "Nouvelle conversation")
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Conversation).where(Conversation.user_id == user.id).order_by(
        Conversation.updated_at.desc()
    )
    if search:
        stmt = stmt.where(Conversation.title.ilike(f"%{search}%"))
    return (await db.execute(stmt)).scalars().all()


async def _get_owned_conversation(db: AsyncSession, conversation_id: uuid.UUID, user: User) -> Conversation:
    conversation = (
        await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    ).scalar_one_or_none()
    if conversation is None or conversation.user_id != user.id:
        # Message volontairement identique dans les deux cas pour ne pas
        # révéler l'existence d'une conversation appartenant à un tiers.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation introuvable")
    return conversation


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = await _get_owned_conversation(db, conversation_id, user)
    stmt = select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
    messages = (await db.execute(stmt)).scalars().all()
    # Construit explicitement la réponse plutôt que de valider `conversation`
    # directement : accéder à `conversation.messages` (relation paresseuse)
    # depuis la validation Pydantic déclenche un lazy-load synchrone qui
    # échoue sur une session asyncio (MissingGreenlet).
    return ConversationDetailOut(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageOut.model_validate(m, from_attributes=True) for m in messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationRename,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = await _get_owned_conversation(db, conversation_id, user)
    conversation.title = payload.title
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = await _get_owned_conversation(db, conversation_id, user)
    await db.delete(conversation)
    await db.commit()
    log_event("conversation_deleted", conversation_id=str(conversation_id))


@router.post("/pii-preview", response_model=PIIPreviewResponse)
async def preview_pii(payload: PIIPreviewRequest):
    """Aperçu des éléments qui seraient supprimés avant envoi (section 15) —
    ne persiste rien, ne contacte aucun service externe.
    """
    result = anonymize(payload.content)
    matches = [
        PIIPreviewMatch(category=m.category, tag=m.tag, excerpt=payload.content[m.start : m.end])
        for m in result.matches
    ]
    return PIIPreviewResponse(
        risk_level=result.risk_level.value,
        blocked=result.blocked,
        matches=matches,
        cleaned_preview=None if result.blocked else result.cleaned_text,
    )


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = await _get_owned_conversation(db, conversation_id, user)

    anonymization = anonymize(payload.content)
    if anonymization.blocked:
        log_event("message_blocked_high_risk_pii", conversation_id=str(conversation_id))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "blocked": True,
                "message": (
                    "Ce message semble contenir une information permettant d'identifier "
                    "une personne (nom, date de naissance, coordonnées, numéro...). Il n'a "
                    "pas été envoyé ni enregistré. Merci de reformuler sans donnée identifiante."
                ),
                "categories": anonymization.categories,
            },
        )

    cleaned_text = anonymization.cleaned_text

    history_rows = (
        await db.execute(
            select(Message.role, Message.content)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
    ).all()
    history = [(role.value, content) for role, content in history_rows]

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=cleaned_text,
        anonymization_applied=anonymization.has_detections,
        anonymization_categories=anonymization.categories or None,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)

    safety = screen_text(cleaned_text)
    specialty, _ = detect_specialty(cleaned_text)
    start_time = time.monotonic()

    async def event_stream() -> AsyncIterator[bytes]:
        assistant_content: str
        documentation_level: DBDocumentationLevel | None
        citations: list[dict] = []
        finalized: FinalizedAnswer | None = None

        if safety.triggered:
            top = safety.highest
            response = build_safety_response(safety)
            assistant_content = response.content
            documentation_level = None
            yield _sse("chunk", {"text": assistant_content})

            db.add(
                SafetyEvent(
                    conversation_id=conversation.id,
                    message_id=user_message.id,
                    category=EventSafetyCategory(top.category.value),
                    confidence=top.confidence,
                    triggered_rules=top.matched_rules,
                )
            )
        else:
            # `specialty` (détection heuristique par mots-clés, cf.
            # app/rag/specialty.py) sert uniquement à la journalisation
            # (retrieval_events.specialty_detected) : l'utiliser comme
            # filtre SQL strict exclurait à tort des documents pertinents
            # en cas de faux positif (ex. une négation comme « pas de
            # traumatisme » déclenche la catégorie « traumatologie »). Le
            # classement par pertinence (fusion + reranking) suffit à
            # départager les documents, quelle que soit leur spécialité.
            retrieval_query = build_retrieval_query(history, cleaned_text)
            candidates = await hybrid_search(db, retrieval_query)
            reranked = get_reranker().score(cleaned_text, candidates)
            selection = select_top_passages(reranked)

            if selection.abstain:
                assistant_content = ABSTENTION_MESSAGE
                documentation_level = DBDocumentationLevel.INSUFFICIENT
                yield _sse("chunk", {"text": assistant_content})
            else:
                user_prompt = build_user_prompt(history, cleaned_text, selection.selected)
                provider = get_llm_provider()
                raw_chunks: list[str] = []
                async for token in provider.stream(SYSTEM_PROMPT, user_prompt):
                    raw_chunks.append(token)
                    yield _sse("chunk", {"text": token})
                raw_answer = "".join(raw_chunks)

                finalized = finalize_answer(raw_answer, selection.selected)
                if finalized.content != raw_answer:
                    yield _sse("revised", {"content": finalized.content})
                assistant_content = finalized.content
                documentation_level = DBDocumentationLevel(finalized.documentation_level.value)
                citations = finalized.citations

            db.add(
                RetrievalEvent(
                    conversation_id=conversation.id,
                    message_id=user_message.id,
                    chunks_retrieved=len(candidates),
                    chunks_used=0 if selection.abstain else len(selection.selected),
                    top_lexical_score=max((c.lexical_score for c in candidates), default=None),
                    top_vector_score=max((c.vector_score for c in candidates), default=None),
                    top_rerank_score=max((c.rerank_score for c in reranked), default=None),
                    abstained=selection.abstain,
                    documentation_level=documentation_level.value if documentation_level else None,
                    specialty_detected=specialty,
                    prompt_version=SYSTEM_PROMPT_VERSION,
                    knowledge_base_version=KNOWLEDGE_BASE_VERSION,
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                )
            )

        assistant_message = Message(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=assistant_content,
            documentation_level=documentation_level,
            citations=citations or None,
        )
        db.add(assistant_message)
        await db.flush()

        if finalized is not None and finalized.verification is not None:
            report = finalized.verification
            status_counts = Counter(c.status.value for c in report.claims)
            db.add(
                ClaimVerification(
                    message_id=assistant_message.id,
                    conversation_id=conversation.id,
                    total_claims=len(report.claims),
                    supported_count=status_counts.get("soutenue", 0),
                    partially_supported_count=status_counts.get("partiellement_soutenue", 0),
                    unsupported_count=status_counts.get("non_soutenue", 0),
                    contradicted_count=status_counts.get("contradictoire", 0),
                    citation_missing_count=status_counts.get("citation_manquante", 0),
                    non_clinical_count=status_counts.get("non_clinique", 0),
                )
            )
            for citation in citations:
                db.add(
                    CitationRecord(
                        message_id=assistant_message.id,
                        conversation_id=conversation.id,
                        document_id=uuid.UUID(citation["document_id"]),
                        chunk_id=uuid.UUID(citation["chunk_id"]),
                        citation_ref=citation["ref"],
                    )
                )

        await db.commit()
        await db.refresh(assistant_message)

        yield _sse(
            "done",
            {
                "message_id": str(assistant_message.id),
                "documentation_level": documentation_level.value if documentation_level else None,
                "citations": citations,
            },
        )

    return StreamingResponse(event_stream(), media_type="text/event-stream")
