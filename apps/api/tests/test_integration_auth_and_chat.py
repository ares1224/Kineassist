"""Tests d'intégration bout-en-bout (nécessitent PostgreSQL + pgvector).

Exécution : `docker compose up -d db` puis, depuis apps/api,
`pytest tests/test_integration_auth_and_chat.py -q`. Si la base n'est pas
disponible, ces tests sont automatiquement ignorés (voir conftest.py).
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.models.user import User, UserRole
from app.core.security import hash_password

pytestmark = pytest.mark.asyncio


async def _client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test", headers={"x-kineassist-client": "1"})


async def test_registration_requires_manual_approval_before_login(db_session):
    async with await _client() as client:
        resp = await client.post(
            "/auth/register",
            json={"email": "kine1@example.com", "password": "motdepasse1", "display_name": "Kiné Un"},
        )
        assert resp.status_code == 201
        assert resp.json()["user"]["is_approved"] is False

        login_resp = await client.post(
            "/auth/login", json={"email": "kine1@example.com", "password": "motdepasse1"}
        )
        assert login_resp.status_code == 403


async def test_approved_user_can_login_and_create_conversation(db_session):
    admin = User(
        email="admin@example.com",
        hashed_password=hash_password("adminpassword1"),
        display_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_approved=True,
    )
    db_session.add(admin)
    await db_session.commit()

    async with await _client() as client:
        await client.post(
            "/auth/register",
            json={"email": "kine2@example.com", "password": "motdepasse1", "display_name": "Kiné Deux"},
        )

        admin_login = await client.post(
            "/auth/login", json={"email": "admin@example.com", "password": "adminpassword1"}
        )
        assert admin_login.status_code == 200

        pending = await client.get("/admin/users?pending_only=true")
        assert pending.status_code == 200
        user_id = next(u["id"] for u in pending.json() if u["email"] == "kine2@example.com")

        approve = await client.post(f"/admin/users/{user_id}/approve")
        assert approve.status_code == 200

        await client.post("/auth/logout")

        login_resp = await client.post(
            "/auth/login", json={"email": "kine2@example.com", "password": "motdepasse1"}
        )
        assert login_resp.status_code == 200

        conv_resp = await client.post("/conversations", json={})
        assert conv_resp.status_code == 201


async def test_message_with_identifying_data_is_blocked_and_not_stored(db_session):
    admin = User(
        email="admin2@example.com",
        hashed_password=hash_password("adminpassword1"),
        display_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_approved=True,
    )
    db_session.add(admin)
    await db_session.commit()

    async with await _client() as client:
        await client.post(
            "/auth/register",
            json={"email": "kine3@example.com", "password": "motdepasse1", "display_name": "Kiné Trois"},
        )
        await client.post("/auth/login", json={"email": "admin2@example.com", "password": "adminpassword1"})
        pending = await client.get("/admin/users?pending_only=true")
        user_id = next(u["id"] for u in pending.json() if u["email"] == "kine3@example.com")
        await client.post(f"/admin/users/{user_id}/approve")
        await client.post("/auth/logout")

        await client.post("/auth/login", json={"email": "kine3@example.com", "password": "motdepasse1"})
        conv_resp = await client.post("/conversations", json={})
        conversation_id = conv_resp.json()["id"]

        msg_resp = await client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "M. Dupont a mal à l'épaule, né le 12/03/1985."},
        )
        assert msg_resp.status_code == 422
        body = msg_resp.json()
        assert body["blocked"] is True

        detail = await client.get(f"/conversations/{conversation_id}")
        assert detail.json()["messages"] == []
