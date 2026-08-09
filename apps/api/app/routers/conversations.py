import asyncio
import json
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.deps import get_current_user
from app.core.logging import log_event
from app.db.base import get_db
from app.llm.factory import get_llm_provider
from app.llm.models import LLMRequest
from app.models.conversation import Conversation
from app.models.events import RetrievalEvent, SafetyEvent
from app.models.events import SafetyCategory as EventSafetyCategory
from app.models.message import DocumentationLevel as DBDocumentationLevel
from app.models.message import Message, MessageRole
from app.models.message import MessageStatus as DBMessageStatus
from app.models.sources import CitationRecord, ClaimVerification
from app.models.user import User
from app.pii.detector import anonymize
from app.rag.fusion import get_reranker, select_top_passages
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
        messages=[MessageOut.model_validate(m, from_attributes=True) for m in messages],  # inclut `status`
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


def _active_model_label() -> str:
    """Nom du modèle configuré pour le fournisseur LLM actif — pour le
    journal opérationnel uniquement (section 40), jamais la clé API.
    """
    settings = get_settings()
    if settings.llm_provider == "groq":
        return settings.groq_model
    if settings.llm_provider == "mock":
        return "mock"
    return settings.llm_model


# Références fortes vers les tâches de génération en cours : nécessaire
# pour qu'une tâche créée par `asyncio.create_task` ne soit jamais
# ramassée par le garbage collector en cours d'exécution (recommandation
# de la documentation `asyncio`), et surtout pour qu'elle continue à
# tourner — et donc à persister sa réponse — même si le client HTTP se
# déconnecte avant la fin (section 26-28 : la base de données reste la
# source de vérité, le flux SSE n'est qu'un confort d'affichage).
_background_generation_tasks: set[asyncio.Task] = set()


async def _generate_and_persist_reply(
    *,
    conversation_id: uuid.UUID,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
    cleaned_text: str,
    history: list[tuple[str, str]],
    safety,
    specialty: str | None,
    start_time: float,
    queue: asyncio.Queue,
) -> None:
    from app.db.base import AsyncSessionLocal

    async def emit(event: str, data: dict) -> None:
        # `message_id` toujours présent, y compris sur le tout premier
        # événement ("status") : le front-end en a besoin dès le départ pour
        # armer son filet de secours (`GET .../messages/{id}`, section 28)
        # avant même de connaître le contenu final.
        await queue.put((event, {"message_id": str(assistant_message_id), **data}))

    async with AsyncSessionLocal() as db:
        try:
            assistant_content: str
            documentation_level: DBDocumentationLevel | None
            citations: list[dict] = []
            finalized: FinalizedAnswer | None = None
            candidates: list = []
            reranked: list = []

            if safety.triggered:
                top = safety.highest
                response = build_safety_response(safety)
                assistant_content = response.content
                documentation_level = None
                await emit("status", {"status": "generating"})
                await emit("token", {"content": assistant_content})

                db.add(
                    SafetyEvent(
                        conversation_id=conversation_id,
                        message_id=user_message_id,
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
                await emit("status", {"status": "retrieving"})
                retrieval_query = build_retrieval_query(history, cleaned_text)
                candidates = await hybrid_search(db, retrieval_query)
                reranked = get_reranker().score(cleaned_text, candidates)
                selection = select_top_passages(reranked)

                if selection.abstain:
                    assistant_content = ABSTENTION_MESSAGE
                    documentation_level = DBDocumentationLevel.INSUFFICIENT
                    await emit("status", {"status": "generating"})
                    await emit("token", {"content": assistant_content})
                else:
                    # Section 23 : le brouillon n'est plus révélé au fil de la
                    # génération. Un kiné qui regarde une réponse se construire
                    # phrase par phrase, puis la voit brutalement remplacée par
                    # une version plus pauvre une fois la vérification passée,
                    # perçoit ça comme un bug — même quand le remplacement est
                    # justifié (affirmation non soutenue retirée). On accumule
                    # donc le flux Groq silencieusement et on ne révèle que le
                    # contenu déjà vérifié, en un seul événement "token" (corrigé
                    # le 2026-08-09 — l'événement "revised" séparé n'est alors
                    # plus nécessaire : il n'y a plus de version antérieure
                    # affichée à corriger).
                    await emit("status", {"status": "generating"})
                    user_prompt = build_user_prompt(history, cleaned_text, selection.selected)
                    provider = get_llm_provider()
                    raw_chunks: list[str] = []
                    async for token in provider.stream(
                        LLMRequest(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
                    ):
                        raw_chunks.append(token)
                    raw_answer = "".join(raw_chunks)

                    if provider.last_finish_reason == "length":
                        # Ne jamais faire vérifier/persister comme
                        # "completed" un brouillon coupé en plein mot — la
                        # vérification pourrait même l'aggraver (une phrase
                        # tronquée ressemble à une affirmation non soutenue
                        # et se ferait retirer, cachant la vraie cause). On
                        # route donc vers le chemin d'échec existant (statut
                        # "failed", bouton Réessayer déjà en place, section
                        # 22) plutôt que d'introduire un statut dédié.
                        raise RuntimeError(
                            "Réponse tronquée avant la fin de la génération "
                            "(finish_reason=length, max_completion_tokens atteint)."
                        )

                    await emit("status", {"status": "verifying"})
                    finalized = finalize_answer(raw_answer, selection.selected, cleaned_text)
                    await emit("token", {"content": finalized.content})
                    assistant_content = finalized.content
                    documentation_level = DBDocumentationLevel(finalized.documentation_level.value)
                    citations = finalized.citations

                db.add(
                    RetrievalEvent(
                        conversation_id=conversation_id,
                        message_id=user_message_id,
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

            assistant_message = await db.get(Message, assistant_message_id)
            assistant_message.content = assistant_content
            assistant_message.documentation_level = documentation_level
            assistant_message.citations = citations or None
            assistant_message.status = DBMessageStatus.COMPLETED
            await db.flush()

            if finalized is not None and finalized.verification is not None:
                report = finalized.verification
                status_counts = Counter(c.status.value for c in report.claims)
                db.add(
                    ClaimVerification(
                        message_id=assistant_message_id,
                        conversation_id=conversation_id,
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
                            message_id=assistant_message_id,
                            conversation_id=conversation_id,
                            document_id=uuid.UUID(citation["document_id"]),
                            chunk_id=uuid.UUID(citation["chunk_id"]),
                            citation_ref=citation["ref"],
                        )
                    )

            await db.commit()

            # Journal structuré sans contenu clinique (section 40) : jamais le
            # prompt, le message, l'historique ni la réponse brute — seuls des
            # identifiants et métriques opérationnelles.
            log_event(
                "message_generated",
                provider=get_settings().llm_provider,
                model=_active_model_label(),
                conversation_id=str(conversation_id),
                message_id=str(assistant_message_id),
                retrieved_chunks=len(candidates),
                status=assistant_message.status.value,
                latency_ms=int((time.monotonic() - start_time) * 1000),
            )

            await emit("citations", {"citations": citations})
            await emit(
                "completed",
                {
                    "message_id": str(assistant_message_id),
                    "documentation_level": documentation_level.value if documentation_level else None,
                },
            )
        except Exception as exc:  # noqa: BLE001 — toute erreur doit être consignée, jamais faire disparaître le message
            await db.rollback()
            log_event(
                "message_generation_failed", conversation_id=str(conversation_id), error=str(exc)
            )
            failed_message = await db.get(Message, assistant_message_id)
            if failed_message is not None:
                failed_message.status = DBMessageStatus.FAILED
                await db.commit()
            await emit("error", {"message_id": str(assistant_message_id), "retryable": True})
        finally:
            await queue.put(None)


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
        status=DBMessageStatus.COMPLETED,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)

    safety = screen_text(cleaned_text)
    specialty, _ = detect_specialty(cleaned_text)
    start_time = time.monotonic()

    # Créé avant toute génération (section 27) : le message assistant existe
    # en base avec un identifiant stable dès le début, quel que soit le sort
    # ultérieur de la connexion HTTP.
    assistant_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content="",
        status=DBMessageStatus.GENERATING,
    )
    db.add(assistant_message)
    await db.commit()
    await db.refresh(assistant_message)

    return _spawn_generation_stream(
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        cleaned_text=cleaned_text,
        history=history,
        safety=safety,
        specialty=specialty,
        start_time=start_time,
    )


def _spawn_generation_stream(
    *,
    conversation_id: uuid.UUID,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
    cleaned_text: str,
    history: list[tuple[str, str]],
    safety,
    specialty: str | None,
    start_time: float,
) -> StreamingResponse:
    queue: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(
        _generate_and_persist_reply(
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            cleaned_text=cleaned_text,
            history=history,
            safety=safety,
            specialty=specialty,
            start_time=start_time,
            queue=queue,
        )
    )
    _background_generation_tasks.add(task)
    task.add_done_callback(_background_generation_tasks.discard)

    async def event_stream() -> AsyncIterator[bytes]:
        # Ne fait que relayer les événements de la tâche de fond : si le
        # client se déconnecte, Starlette cesse simplement d'itérer ici —
        # la tâche, elle, continue et persiste son résultat indépendamment.
        while True:
            item = await queue.get()
            if item is None:
                break
            event_name, data = item
            yield _sse(event_name, data)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/{conversation_id}/messages/{message_id}/retry")
async def retry_message(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Régénère uniquement la réponse assistant ayant échoué (section 22) :
    ne duplique jamais le message utilisateur déclencheur, ne touche à
    aucun autre message de la conversation — seule cette ligne assistant
    est réinitialisée puis régénérée, avec le même identifiant.
    """
    conversation = await _get_owned_conversation(db, conversation_id, user)

    assistant_message = (
        await db.execute(
            select(Message).where(Message.id == message_id, Message.conversation_id == conversation.id)
        )
    ).scalar_one_or_none()
    if assistant_message is None or assistant_message.role != MessageRole.ASSISTANT:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message introuvable")
    if assistant_message.status != DBMessageStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seul un message en échec peut être régénéré.",
        )

    triggering_user_message = (
        await db.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation.id,
                Message.created_at < assistant_message.created_at,
                Message.role == MessageRole.USER,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if triggering_user_message is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Message utilisateur déclencheur introuvable."
        )

    history_rows = (
        await db.execute(
            select(Message.role, Message.content)
            .where(
                Message.conversation_id == conversation.id,
                Message.created_at < triggering_user_message.created_at,
            )
            .order_by(Message.created_at)
        )
    ).all()
    history = [(role.value, content) for role, content in history_rows]

    cleaned_text = triggering_user_message.content  # déjà anonymisé (contenu tel que persisté)
    safety = screen_text(cleaned_text)
    specialty, _ = detect_specialty(cleaned_text)

    assistant_message.content = ""
    assistant_message.status = DBMessageStatus.GENERATING
    assistant_message.documentation_level = None
    assistant_message.citations = None
    await db.commit()

    return _spawn_generation_stream(
        conversation_id=conversation.id,
        user_message_id=triggering_user_message.id,
        assistant_message_id=assistant_message.id,
        cleaned_text=cleaned_text,
        history=history,
        safety=safety,
        specialty=specialty,
        start_time=time.monotonic(),
    )


@router.get("/{conversation_id}/messages/{message_id}", response_model=MessageOut)
async def get_message(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Filet de sécurité (section 28) : si le flux SSE est interrompu avant
    l'événement `completed`, le front-end peut interroger directement le
    statut/contenu final de ce message précis plutôt que de le perdre.
    """
    await _get_owned_conversation(db, conversation_id, user)
    message = (
        await db.execute(
            select(Message).where(Message.id == message_id, Message.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message introuvable")
    return MessageOut.model_validate(message, from_attributes=True)
