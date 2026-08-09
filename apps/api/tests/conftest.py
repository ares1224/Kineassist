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

import os
from pathlib import Path

# Force des valeurs de cookies adaptées aux tests (HTTP en mémoire, même
# origine) avant tout import de `app.*` — indépendamment de ce que contient
# `.env` sur la machine du développeur (ex. configuré en `secure`/`none`
# pour un déploiement cross-site réel : un cookie `Secure` est refusé par
# tout client sur une connexion non-HTTPS, y compris le client de test).
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("COOKIE_SAMESITE", "lax")

# Les tests d'intégration ne doivent jamais dépendre du vrai fournisseur
# d'embeddings Voyage AI : `hybrid_search` l'appelle pour chaque requête, et
# le compte Voyage configuré (sans moyen de paiement, voir
# `VoyageEmbeddingProvider`) est limité à quelques requêtes/minute — un
# `.env` de développeur avec `EMBEDDING_PROVIDER=voyage` faisait donc
# dépendre toute la suite d'un quota réseau partagé avec l'usage manuel de
# l'application, avec des tests qui semblaient "bloqués" plusieurs minutes
# (retries 429) plutôt qu'échouer proprement (observé le 2026-08-08).
os.environ.setdefault("EMBEDDING_PROVIDER", "mock")

# Même principe pour le fournisseur LLM (section 8+) : `LLM_PROVIDER=groq`
# dans `.env` d'un développeur faisait exécuter de vrais appels à l'API Groq
# payante à chaque test d'intégration passant par `/conversations/.../
# messages` (confirmé le 2026-08-09 : logs "provider=groq" pendant la suite
# de tests) — même risque de quota/latence partagé que pour Voyage, sur un
# chemin encore plus fréquemment testé. `MockLLMProvider` restitue
# fidèlement le passage `[1]` du prompt (voir `app/llm/mock_provider.py`),
# suffisant pour exercer citations/vérification/abstention de bout en bout.
os.environ.setdefault("LLM_PROVIDER", "mock")


def _test_db_url(url: str) -> str:
    """Ajoute le suffixe `_test` au nom de la base contenu dans `url`."""
    base, _, dbname = url.rpartition("/")
    return f"{base}/{dbname}_test" if dbname and not dbname.endswith("_test") else url


# Les tests ne doivent JAMAIS s'exécuter contre la base utilisée par
# l'application en cours d'usage manuel (dev/démo) : la fixture ci-dessous
# vide les tables à chaque test (TRUNCATE), ce qui a déjà effacé des
# comptes/documents de démonstration en cours de session par le passé.
# On dérive donc une base `<nom>_test` distincte à partir de `.env`, sans
# jamais écraser un `DATABASE_URL`/`DATABASE_URL_SYNC` déjà présent dans le
# véritable environnement du processus (ex. CI qui définit explicitement
# une base de test dédiée).
if "DATABASE_URL" not in os.environ or "DATABASE_URL_SYNC" not in os.environ:
    try:
        from dotenv import dotenv_values

        _env_path = Path(__file__).resolve().parents[1] / ".env"
        _file_env = dotenv_values(_env_path) if _env_path.exists() else {}
    except ImportError:  # pragma: no cover
        _file_env = {}

    for _key in ("DATABASE_URL", "DATABASE_URL_SYNC"):
        if _key not in os.environ:
            _raw = _file_env.get(_key)
            if _raw:
                os.environ[_key] = _test_db_url(_raw)

import pytest
import pytest_asyncio


def _ensure_test_database_exists(sync_url: str) -> None:
    """Crée la base de test si elle n'existe pas encore (idempotent).

    Se connecte à la base `postgres` de maintenance (toujours présente sur
    une instance PostgreSQL) pour émettre un `CREATE DATABASE`, qui ne peut
    pas s'exécuter dans une transaction normale — d'où `autocommit=True`.
    """
    import psycopg

    plain_url = sync_url.replace("postgresql+psycopg://", "postgresql://")
    base, _, dbname = plain_url.rpartition("/")
    maintenance_url = f"{base}/postgres"

    with psycopg.connect(maintenance_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{dbname}"')

    # Extensions requises par le schéma (colonnes `vector(...)`, recherche
    # par similarité trigramme) — absentes par défaut d'une base fraîchement
    # créée, contrairement à la base de dev provisionnée manuellement.
    with psycopg.connect(plain_url, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")


# `True` une fois le schéma (re)créé pour ce process pytest — évite de
# reconstruire toutes les tables à chaque test (coûteux) tout en garantissant
# qu'un changement de modèle depuis la dernière exécution est bien reflété :
# `create_all` seul ne fait qu'ajouter les tables manquantes, jamais les
# colonnes ajoutées à une table déjà existante sur la base de test persistée
# sur disque entre deux exécutions de la suite.
_schema_rebuilt = False


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """`app.core.rate_limit.limiter` est un singleton créé une seule fois à
    l'import du module, avec un stockage en mémoire partagé par tout le
    process pytest (pas par test). Les routes `/auth/register` (5/min) et
    `/auth/login` (10/min) sont volontairement strictes en production, mais
    plusieurs tests appellent chacun ces routes pour créer leur propre
    utilisateur — sans réinitialisation, les compteurs s'accumulent au fil
    de la suite et finissent par déclencher un vrai 429 sur un test qui n'a
    rien à voir avec le rate limiting (observé le 2026-08-08, une fois la
    suite devenue assez rapide pour que plusieurs tests tombent dans la même
    fenêtre glissante d'une minute).
    """
    from app.core.rate_limit import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest_asyncio.fixture
async def db_session():
    global _schema_rebuilt

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.config import get_settings
    from app.db.base import Base, engine

    await engine.dispose()

    try:
        _ensure_test_database_exists(get_settings().database_url_sync)
        async with engine.begin() as conn:
            if not _schema_rebuilt:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
                _schema_rebuilt = True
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
