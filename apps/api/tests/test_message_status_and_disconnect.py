"""Tests d'intégration : persistance de la réponse même si le flux SSE est
interrompu côté client (sections 26-28) — nécessite PostgreSQL (voir
conftest.py, skip sinon).
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.security import hash_password
from app.main import app
from app.models.knowledge import DocumentStatus, KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.models.message import Message, MessageRole, MessageStatus
from app.models.user import User, UserRole
from app.rag.embeddings import get_embedding_provider

pytestmark = pytest.mark.asyncio


async def _client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test", headers={"x-kineassist-client": "1"})


async def _make_approved_kine_and_conversation(db_session, client: AsyncClient, email: str) -> str:
    admin = User(
        email=f"admin-{email}",
        hashed_password=hash_password("adminpassword1"),
        display_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_approved=True,
    )
    db_session.add(admin)
    await db_session.commit()

    await client.post(
        "/auth/register", json={"email": email, "password": "motdepasse1", "display_name": "Kiné Test"}
    )
    await client.post("/auth/login", json={"email": f"admin-{email}", "password": "adminpassword1"})
    pending = await client.get("/admin/users?pending_only=true")
    user_id = next(u["id"] for u in pending.json() if u["email"] == email)
    await client.post(f"/admin/users/{user_id}/approve")
    await client.post("/auth/logout")

    await client.post("/auth/login", json={"email": email, "password": "motdepasse1"})
    conv_resp = await client.post("/conversations", json={})
    return conv_resp.json()["id"]


async def _seed_validated_document(db_session, content: str) -> None:
    source = KnowledgeSource(name="Test Source", organization_type="test")
    db_session.add(source)
    await db_session.flush()
    document = KnowledgeDocument(
        source_id=source.id, title="Document de test", specialty="musculosquelettique",
        checksum="c", status=DocumentStatus.VALIDATED,
    )
    db_session.add(document)
    await db_session.flush()
    embedder = get_embedding_provider()
    [vector] = await embedder.embed([content])
    db_session.add(
        KnowledgeChunk(document_id=document.id, chunk_index=0, content=content, token_count=10, embedding=vector)
    )
    await db_session.commit()


async def test_assistant_message_created_with_generating_status_immediately(db_session):
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(db_session, client, "kine.status@example.com")

        # Un client qui n'attend pas la fin du flux (ex. déconnexion) doit
        # tout de même voir le message assistant apparaître en base
        # rapidement, avec un statut de progression — jamais absent.
        async with client.stream(
            "POST", f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine, aggravée par l'élévation du bras."},
        ) as response:
            assert response.status_code == 200
            async for _chunk in response.aiter_bytes():
                break  # simule une déconnexion après le tout premier octet reçu

    # Le message assistant doit exister quasi immédiatement (créé avant la
    # génération elle-même), même si le flux n'a pas été lu jusqu'au bout.
    messages = (
        await db_session.execute(
            select(Message).where(Message.role == MessageRole.ASSISTANT).order_by(Message.created_at)
        )
    ).scalars().all()
    assert len(messages) == 1
    assert messages[0].status in (MessageStatus.GENERATING, MessageStatus.COMPLETED)


async def test_response_still_persisted_after_client_disconnects_mid_stream(db_session):
    """Cœur de la garantie de robustesse (section 28) : même si le client
    arrête de lire le flux SSE avant l'événement `completed`, la tâche de
    génération continue en tâche de fond et persiste la réponse finale.
    """
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(db_session, client, "kine.disco@example.com")

        async with client.stream(
            "POST", f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine, aggravée par l'élévation du bras."},
        ) as response:
            async for _chunk in response.aiter_bytes():
                break  # déconnexion simulée avant la fin du flux

    # Laisse le temps à la tâche de fond (non liée à la connexion HTTP
    # fermée ci-dessus) de terminer la génération et le commit.
    for _ in range(50):
        messages = (
            await db_session.execute(
                select(Message).where(Message.role == MessageRole.ASSISTANT)
            )
        ).scalars().all()
        if messages and messages[0].status == MessageStatus.COMPLETED:
            break
        await asyncio.sleep(0.2)

    assert len(messages) == 1
    assistant_message = messages[0]
    assert assistant_message.status == MessageStatus.COMPLETED
    assert assistant_message.content  # jamais vide : la réponse a bien été calculée et enregistrée


async def test_get_message_endpoint_returns_final_state(db_session):
    """Filet de sécurité explicite (section 28) : le front-end peut
    interroger un message précis par son identifiant pour récupérer son
    état final si le flux SSE a été manqué."""
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(db_session, client, "kine.getmsg@example.com")

        resp = await client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine, aggravée par l'élévation du bras."},
        )
        assert resp.status_code == 200

        detail = await client.get(f"/conversations/{conversation_id}")
        assistant_message_id = next(
            m["id"] for m in detail.json()["messages"] if m["role"] == "assistant"
        )

        single = await client.get(f"/conversations/{conversation_id}/messages/{assistant_message_id}")
        assert single.status_code == 200
        body = single.json()
        assert body["status"] == "completed"
        assert body["content"]


async def test_get_message_rejects_other_users_conversation(db_session):
    async with await _client() as owner_client:
        conversation_id = await _make_approved_kine_and_conversation(
            db_session, owner_client, "kine.owner2@example.com"
        )
        resp = await owner_client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine."},
        )
        assert resp.status_code == 200
        detail = await owner_client.get(f"/conversations/{conversation_id}")
        assistant_message_id = next(
            m["id"] for m in detail.json()["messages"] if m["role"] == "assistant"
        )

    async with await _client() as other_client:
        await _make_approved_kine_and_conversation(db_session, other_client, "kine.intruder2@example.com")
        resp = await other_client.get(f"/conversations/{conversation_id}/messages/{assistant_message_id}")
        assert resp.status_code == 404


async def test_retry_regenerates_failed_message_without_duplicating_user_message(db_session):
    """Section 22 : le bouton Réessayer ne doit ni dupliquer le message
    utilisateur déclencheur, ni toucher les autres messages."""
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(db_session, client, "kine.retry@example.com")

        resp = await client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine, aggravée par l'élévation du bras."},
        )
        assert resp.status_code == 200

        detail = await client.get(f"/conversations/{conversation_id}")
        messages_before = detail.json()["messages"]
        assert len(messages_before) == 2
        assistant_message_id = next(m["id"] for m in messages_before if m["role"] == "assistant")
        user_message_id = next(m["id"] for m in messages_before if m["role"] == "user")

    # Force artificiellement l'échec pour tester la régénération, sans
    # dépendre d'une vraie panne (le pipeline a déjà réussi ci-dessus).
    from sqlalchemy import update

    await db_session.execute(
        update(Message).where(Message.id == assistant_message_id).values(status=MessageStatus.FAILED)
    )
    await db_session.commit()

    async with await _client() as client2:
        await client2.post("/auth/login", json={"email": "kine.retry@example.com", "password": "motdepasse1"})
        retry_resp = await client2.post(f"/conversations/{conversation_id}/messages/{assistant_message_id}/retry")
        assert retry_resp.status_code == 200

        detail_after = await client2.get(f"/conversations/{conversation_id}")
        messages_after = detail_after.json()["messages"]

    assert len(messages_after) == 2  # aucun message dupliqué
    assert {m["id"] for m in messages_after} == {assistant_message_id, user_message_id}
    regenerated = next(m for m in messages_after if m["id"] == assistant_message_id)
    assert regenerated["status"] == "completed"
    assert regenerated["content"]


async def test_truncated_generation_is_marked_failed_not_completed(db_session, monkeypatch):
    """Reproduction du bug signalé le 2026-08-09 (section 21/22) : une
    réponse coupée en plein mot par `max_completion_tokens` (Groq renvoie
    `finish_reason: "length"`) ne doit jamais être persistée/affichée comme
    "completed" — elle doit suivre le chemin d'échec existant (statut
    "failed", bouton Réessayer déjà en place), jamais un statut silencieux.
    """
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    from collections.abc import AsyncIterator

    from app.llm.base import LLMProvider
    from app.llm.models import LLMRequest, LLMResponse

    class _TruncatingProvider(LLMProvider):
        def __init__(self) -> None:
            self.last_finish_reason: str | None = None

        async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
            yield "Réaliser le test de sk"
            self.last_finish_reason = "length"

        async def generate(self, request: LLMRequest) -> LLMResponse:
            raise NotImplementedError

    monkeypatch.setattr(
        "app.routers.conversations.get_llm_provider", lambda: _TruncatingProvider()
    )

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(
            db_session, client, "kine.truncated@example.com"
        )

        resp = await client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur liée à une tendinopathie de la coiffe des rotateurs."},
        )
        assert resp.status_code == 200

        detail = await client.get(f"/conversations/{conversation_id}")
        assistant_message = next(m for m in detail.json()["messages"] if m["role"] == "assistant")

    assert assistant_message["status"] == "failed"


async def test_retry_rejects_non_failed_message(db_session):
    await _seed_validated_document(db_session, "Contenu de test sur la tendinopathie de la coiffe des rotateurs.")

    async with await _client() as client:
        conversation_id = await _make_approved_kine_and_conversation(db_session, client, "kine.retryok@example.com")

        resp = await client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Douleur d'épaule depuis une semaine, aggravée par l'élévation du bras."},
        )
        assert resp.status_code == 200

        detail = await client.get(f"/conversations/{conversation_id}")
        assistant_message_id = next(m["id"] for m in detail.json()["messages"] if m["role"] == "assistant")

        retry_resp = await client.post(f"/conversations/{conversation_id}/messages/{assistant_message_id}/retry")

    assert retry_resp.status_code == 409
