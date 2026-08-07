# Architecture

## Vue d'ensemble

```mermaid
flowchart TB
    subgraph Frontend["apps/web — Next.js App Router, TypeScript strict"]
        Chat[Interface conversationnelle]
        Admin[Interface d'administration]
    end

    subgraph Backend["apps/api — FastAPI"]
        Auth[core/security.py, core/deps.py\nJWT en cookies httpOnly, rôles kine/admin]
        PII[app/pii/detector.py\nAnonymisation avant tout stockage/LLM]
        Safety[app/safety/red_flags.py\nDrapeaux rouges, court-circuite le raisonnement]
        Ingestion[app/services/ingestion.py\nextraction → chunking → embeddings]
        RAGPipeline[app/rag/*\nrecherche hybride, reranking,\ngénération, vérification, abstention]
    end

    PG[(PostgreSQL 16 + pgvector + pg_trgm)]
    LLMProvider[[LLM: mock | Anthropic]]
    EmbedProvider[[Embeddings: mock | ...]]

    Chat -->|fetch, cookies credentials:include| Auth
    Chat -->|SSE| RAGPipeline
    Admin -->|upload multipart| Ingestion
    Auth --> PG
    PII --> Safety
    Safety --> RAGPipeline
    RAGPipeline --> PG
    RAGPipeline --> LLMProvider
    Ingestion --> PG
    Ingestion --> EmbedProvider
    RAGPipeline --> EmbedProvider
```

## Backend (`apps/api`)

| Couche | Fichiers | Rôle |
|---|---|---|
| Config | `app/config.py` | Variables d'environnement typées (Pydantic Settings) |
| Modèles | `app/models/*.py` | SQLAlchemy 2.0 async — schéma décrit dans le cahier des charges (section 6) |
| Migrations | `apps/api/alembic/` | Schéma versionné, active `vector` et `pg_trgm` |
| Auth | `app/core/security.py`, `app/core/deps.py`, `app/routers/auth.py` | JWT (access + refresh) en cookies httpOnly/SameSite=Lax, rôles `kine`/`admin`, validation manuelle |
| Anonymisation | `app/pii/detector.py` | Détection déterministe (regex + heuristiques), risque none/low/medium/high, blocage si élevé |
| Sécurité clinique | `app/safety/red_flags.py` | Règles déterministes combinant motifs + cooccurrence, 14 catégories |
| RAG | `app/rag/*.py` | Chunking, embeddings (abstraction), recherche hybride, fusion RRF, reranking, prompt, génération, vérification |
| Ingestion | `app/services/ingestion.py`, `app/rag/extraction.py` | Extraction multi-format → chunking → embeddings → stockage |
| Admin | `app/routers/admin_*.py` | Gestion utilisateurs, sources, documents, requête de test |
| Sécurité applicative | `app/core/middleware.py`, `app/core/rate_limit.py` | En-têtes de sécurité, CSRF, limitation de débit |

Toute la logique de décision critique (anonymisation, drapeaux rouges, chunking, fusion,
vérification, orchestration du pipeline) est **pure et testée sans dépendance à la base de
données** — voir `apps/api/tests/`. Seules la recherche hybride (`app/rag/retrieval.py`) et
l'ingestion touchent directement PostgreSQL.

## Frontend (`apps/web`)

- **App Router** avec des segments dédiés : `/login`, `/register`, `/` et `/c/[id]` (chat),
  `/admin/*` (protégé par rôle), `/privacy`, `/data-retention`, `/account`.
- **Streaming** : `lib/api.ts#sendMessageStream` consomme le flux SSE de
  `/conversations/{id}/messages` (`event: chunk|revised|done`).
- **Rendu Markdown sécurisé** : `react-markdown` + `remark-gfm`, sans `dangerouslySetInnerHTML` ;
  les citations `[1]` sont transformées en puces cliquables via un plugin remark dédié
  (`lib/remark-citations.ts`).
- **État d'authentification** : contexte React (`lib/auth-context.tsx`) interrogeant `/auth/me` ;
  gardes de route côté client (`components/require-auth.tsx`).
- **Style** : Tailwind CSS v4 avec jetons de couleur clair/sombre (`app/globals.css`), composants
  inspirés de shadcn/ui écrits localement (`components/ui/*`) pour éviter une dépendance externe
  supplémentaire tout en gardant une base cohérente et accessible.

## Choix techniques notables

- **Abstractions fournisseur** (`app/llm/` — `base.py`/`factory.py`, `embeddings.py`) : permettent
  de changer de LLM/modèle d'embeddings/reranker sans toucher au reste du pipeline (section 5 du cahier des
  charges). Le mock est explicitement identifié comme tel dans le code et les réponses qu'il
  produit.
- **Aucune table `patients` / `medical_records`** : le schéma ne comporte que `users`,
  `conversations`, `messages`, `knowledge_*`, `retrieval_events`, `safety_events`, `feedback` —
  conformément à la section 6. Les conversations sont indépendantes, aucune relation ne les lie
  entre elles.
- **`retrieval_events` / `safety_events`** ne stockent que des métriques et catégories techniques,
  jamais de texte clinique.
