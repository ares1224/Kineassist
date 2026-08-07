"""Tests d'intégration : import contrôlé PEDro/DiTA (section 9) — nécessite
PostgreSQL (voir conftest.py, skip sinon). Aucun appel réseau réel vers
Crossref (le DOI de vérification est monkeypatché)."""

from httpx import ASGITransport, AsyncClient

from app.core.security import hash_password
from app.main import app
from app.models.knowledge import DocumentStatus, KnowledgeSource
from app.models.user import User, UserRole


async def _make_admin_client_and_source(db):
    source = KnowledgeSource(name="PEDro", organization_type="physiotherapy_database")
    db.add(source)
    admin = User(
        email="admin.pedro@example.com",
        hashed_password=hash_password("adminpassword1"),
        display_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_approved=True,
    )
    db.add(admin)
    await db.commit()
    await db.refresh(source)

    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test", headers={"x-kineassist-client": "1"})
    await client.post("/auth/login", json={"email": "admin.pedro@example.com", "password": "adminpassword1"})
    return client, source


async def test_import_pedro_record_creates_candidate_never_validated(db_session, monkeypatch):
    async def fake_verify_doi(self, doi):
        return None  # DOI non vérifiable : ne doit pas bloquer l'import

    from app.sources.crossref.client import CrossrefClient

    monkeypatch.setattr(CrossrefClient, "verify_doi", fake_verify_doi)

    client, source = await _make_admin_client_and_source(db_session)
    resp = await client.post(
        "/admin/sources/import/pedro",
        json={
            "pedro_id": "12345",
            "source_id": str(source.id),
            "title": "Vestibular rehabilitation exercises for unilateral vestibular hypofunction",
            "authors": ["Smith J", "Doe A"],
            "specialty": "vestibular",
            "publication_type": "clinical trial",
            "category": "vestibular disorders",
            "pedro_score": 8,
            "problem": "unilateral vestibular hypofunction",
            "intervention": "gaze stabilization exercises",
            "body_part": "vestibular system",
            "subdiscipline": "vestibular rehabilitation",
            "url": "https://pedro.org.au/english/search/record/12345",
        },
    )
    await client.aclose()
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == DocumentStatus.CLINICAL_REVIEW.value
    assert body["chunk_count"] == 1


async def test_import_pedro_record_rejects_duplicate(db_session, monkeypatch):
    async def fake_verify_doi(self, doi):
        return None

    from app.sources.crossref.client import CrossrefClient

    monkeypatch.setattr(CrossrefClient, "verify_doi", fake_verify_doi)

    client, source = await _make_admin_client_and_source(db_session)
    payload = {
        "pedro_id": "99999",
        "source_id": str(source.id),
        "title": "BPPV repositioning maneuvers: a randomized controlled trial",
        "authors": ["Lee K"],
        "specialty": "vestibular",
        "url": "https://pedro.org.au/english/search/record/99999",
    }
    first = await client.post("/admin/sources/import/pedro", json=payload)
    assert first.status_code == 201
    second = await client.post("/admin/sources/import/pedro", json=payload)
    await client.aclose()
    assert second.status_code == 409


async def test_import_dita_record_creates_candidate(db_session, monkeypatch):
    async def fake_verify_doi(self, doi):
        return None

    from app.sources.crossref.client import CrossrefClient

    monkeypatch.setattr(CrossrefClient, "verify_doi", fake_verify_doi)

    client, source = await _make_admin_client_and_source(db_session)
    resp = await client.post(
        "/admin/sources/import/dita",
        json={
            "dita_id": "d456",
            "source_id": str(source.id),
            "title": "Diagnostic accuracy of the head impulse test for acute vestibular syndrome",
            "authors": ["Newman-Toker D"],
            "specialty": "vestibular",
            "condition": "acute vestibular syndrome",
            "diagnostic_test": "head impulse test",
            "url": "https://dita.org.au/record/d456",
        },
    )
    await client.aclose()
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == DocumentStatus.CLINICAL_REVIEW.value
