"""Fixtures partagées.

Les tests unitaires purs (pii, red_flags, chunking, fusion, verification,
pipeline) ne dépendent d'aucune base de données et s'exécutent toujours.

Les tests d'intégration nécessitent une instance PostgreSQL + pgvector
accessible via `DATABASE_URL` (voir `.env` / `docker compose up db`). S'ils
ne peuvent pas s'y connecter, ils sont automatiquement ignorés (skip)
plutôt que de faire échouer la suite.

Isolation : la fixture s'assure que le schéma existe (`create_all`,
idempotent — n'écrase jamais un schéma déjà géré par Alembic) puis vide les
tables applicatives avant/après chaque test par `TRUNCATE ... CASCADE`.
Elle ne fait jamais de `DROP TABLE` : contrairement à une v1 précédente de
ce fichier, elle ne peut donc pas détruire le schéma d'une base de
développement partagée entre les tests et l'usage manuel de l'application.
"""

from __future__ import annotations

import pytest
import pytest_asyncio


@pytest_asyncio.fixture
async def db_session():
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.base import Base, engine

    await engine.dispose()

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:  # pragma: no cover - environnement sans DB
        pytest.skip(f"PostgreSQL indisponible pour les tests d'intégration : {exc}")

    table_names = [t.name for t in Base.metadata.sorted_tables]

    async def _truncate() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {', '.join(table_names)} RESTART IDENTITY CASCADE"))

    await _truncate()

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session

    await _truncate()
    await engine.dispose()
