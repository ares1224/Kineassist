# KinéAssist

Assistant conversationnel de raisonnement clinique **réservé aux masseurs-kinésithérapeutes**.
KinéAssist aide à formuler des hypothèses différentielles, repérer les drapeaux rouges, identifier
les questions cliniques complémentaires et consulter des recommandations documentées — **il ne
pose jamais de diagnostic autonome** et ne remplace ni l'examen clinique, ni le médecin, ni les
services d'urgence, ni les recommandations professionnelles officielles.

> **Statut** : MVP fonctionnel et testé (backend + frontend + pipeline RAG + garde-fous de sécurité
> clinique). Le fournisseur LLM et le fournisseur d'embeddings sont en mode *mock* par défaut
> (aucune clé API requise) — voir [Fournisseurs LLM / embeddings](#fournisseurs-llm--embeddings)
> pour brancher un fournisseur réel. Voir [Limites connues](#limites-connues-du-mvp) avant toute
> utilisation clinique réelle.

## Sommaire

- [Architecture](#architecture)
- [Démarrage rapide (Docker)](#démarrage-rapide-docker)
- [Développement local sans Docker](#développement-local-sans-docker)
- [Comptes de démonstration](#comptes-de-démonstration)
- [Tests](#tests)
- [Fournisseurs LLM / embeddings](#fournisseurs-llm--embeddings)
- [Documentation complémentaire](#documentation-complémentaire)
- [Limites connues du MVP](#limites-connues-du-mvp)

## Architecture

Monorepo :

```
kine/
├── apps/
│   ├── api/            # FastAPI (Python) — auth, anonymisation, RAG, sécurité, admin
│   └── web/             # Next.js (App Router, TypeScript strict) — chat + admin UI
├── compliance/           # Finalité, flux de données, modèle de menace, plan d'évaluation
├── docs/                 # Architecture, RAG, sécurité, déploiement
├── docker-compose.yml
└── .env.example
```

```mermaid
flowchart LR
    subgraph Client
        WEB[Next.js — chat + admin]
    end
    subgraph API[FastAPI]
        AUTH[Auth JWT + rôles]
        PII[Anonymisation]
        SAFETY[Drapeaux rouges]
        RAG[Pipeline RAG]
        ADMIN[Admin documentaire]
    end
    DB[(PostgreSQL + pgvector)]
    LLM[[Fournisseur LLM\nmock ou Anthropic]]

    WEB -- cookies httpOnly --> AUTH
    WEB -- message --> PII
    PII -- texte nettoyé --> SAFETY
    SAFETY -- si sûr --> RAG
    RAG -- recherche hybride --> DB
    RAG -- génération fondée sur sources --> LLM
    ADMIN -- ingestion / validation --> DB
```

Voir [docs/architecture.md](docs/architecture.md) pour le détail des composants et
[docs/rag-pipeline.md](docs/rag-pipeline.md) pour le pipeline anti-hallucination complet
(anonymisation → drapeaux rouges → recherche hybride → reranking → génération → vérification →
abstention).

## Démarrage rapide (Docker)

Prérequis : Docker + Docker Compose.

```bash
cp .env.example .env
# Générer un secret JWT fort :
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
# -> coller la valeur dans JWT_SECRET_KEY (.env)

docker compose up --build
```

- Frontend : http://localhost:3000
- API : http://localhost:8000 (docs interactives : http://localhost:8000/docs en développement)
- PostgreSQL + pgvector : localhost:5432

Les migrations Alembic s'exécutent automatiquement au démarrage du conteneur `api`
(`alembic upgrade head`).

Pour charger des données de démonstration fictives (comptes + document validé + chunks indexés) :

```bash
docker compose exec api python -m scripts.seed_demo
```

Identifiants créés :

| Rôle  | E-mail                   | Mot de passe      |
|-------|---------------------------|-------------------|
| admin | admin.demo@example.com    | admindemodemo1    |
| kiné  | kine.demo@example.com     | demodemodemo1     |

## Développement local sans Docker

### PostgreSQL + pgvector sans Docker (Windows)

Cette voie ne nécessite ni Docker Desktop ni WSL — uniquement les binaires PostgreSQL
"portables" (zip, sans installeur ni service Windows) et un compilateur C pour l'extension
`pgvector`. Testée et fonctionnelle sur cette base de code.

**Prérequis** : Visual Studio Build Tools avec le workload « Desktop development with C++ »
(fournit `cl.exe`/`nmake.exe` via `vcvarsall.bat`). Si absent, installez-le depuis
[visualstudio.microsoft.com/visual-cpp-build-tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/).

1. **Télécharger et extraire PostgreSQL** (binaires portables, ~310 Mo) :
   ```bash
   mkdir -p .tools && cd .tools
   curl -L -o postgres.zip "https://get.enterprisedb.com/postgresql/postgresql-16.14-2-windows-x64-binaries.zip"
   unzip -q postgres.zip && rm postgres.zip   # crée .tools/pgsql
   ```
2. **Initialiser une instance locale** (répertoire de données dans `.tools/pgdata`, jamais dans
   `Program Files` — aucun droit administrateur requis) :
   ```bash
   echo "un_mot_de_passe_dev" > .tools/pwfile.txt
   ./pgsql/bin/initdb.exe -D "$(pwd)/pgdata" -U kineassist --pwfile="$(pwd)/pwfile.txt" -E UTF8 --locale=C
   rm .tools/pwfile.txt
   ```
3. **Démarrer le serveur** (processus normal, pas un service Windows — port 5433 pour éviter
   tout conflit avec une éventuelle instance existante) :
   ```bash
   ./pgsql/bin/pg_ctl.exe -D "$(pwd)/pgdata" -o "-p 5433" -l "$(pwd)/pg.log" start
   ```
   Pour l'arrêter plus tard : `./pgsql/bin/pg_ctl.exe -D "$(pwd)/pgdata" stop`.
4. **Créer la base applicative** :
   ```bash
   PGPASSWORD=un_mot_de_passe_dev ./pgsql/bin/createdb.exe -h 127.0.0.1 -p 5433 -U kineassist kineassist
   ```
5. **Compiler et installer pgvector** depuis les sources, avec l'environnement Visual Studio :
   ```powershell
   $env:PGROOT = "<chemin absolu>\.tools\pgsql"
   cmd /c '"<chemin VS BuildTools>\VC\Auxiliary\Build\vcvars64.bat" && cd /d "<chemin>\.tools\pgvector" && nmake /f Makefile.win && nmake /f Makefile.win install'
   ```
   (cloner d'abord `https://github.com/pgvector/pgvector` dans `.tools/pgvector`, idéalement le
   tag `v0.8.0` pour rester aligné avec `requirements.txt`.)
6. **Renseigner `.env`** avec l'instance locale (port 5433) :
   ```
   DATABASE_URL=postgresql+asyncpg://kineassist:un_mot_de_passe_dev@127.0.0.1:5433/kineassist
   DATABASE_URL_SYNC=postgresql+psycopg://kineassist:un_mot_de_passe_dev@127.0.0.1:5433/kineassist
   ```
   Les migrations Alembic (`alembic upgrade head`, voir plus bas) activent elles-mêmes les
   extensions `vector` et `pg_trgm` sur la base applicative.

> ⚠️ Les tests d'intégration (`pytest`) vident (`TRUNCATE`) les tables applicatives de la base
> pointée par `DATABASE_URL` avant/après chaque test. Ne faites jamais pointer `DATABASE_URL` vers
> une base contenant des données auxquelles vous tenez ; après avoir lancé les tests, relancez
> `python -m scripts.seed_demo` si vous aviez des données de démonstration.

### Backend (`apps/api`)

```bash
cd apps/api
python -m venv .venv
.venv/Scripts/activate      # ou source .venv/bin/activate sous Unix
pip install -r requirements-dev.txt
cp ../../.env.example ../../.env   # puis ajuster DATABASE_URL vers une instance Postgres+pgvector locale
alembic upgrade head
uvicorn app.main:app --reload
```

> Les tests unitaires purs (anonymisation, drapeaux rouges, chunking, fusion, vérification,
> pipeline) ne nécessitent **aucune base de données** — voir [Tests](#tests). Seuls les tests
> d'intégration et le serveur applicatif complet nécessitent PostgreSQL + pgvector.

### Frontend (`apps/web`)

```bash
cd apps/web
npm install
cp ../../.env.example .env.local   # NEXT_PUBLIC_API_URL suffit en local
npm run dev
```

## Comptes de démonstration

Voir la table ci-dessus (`scripts/seed_demo.py`). Ces comptes et ce document sont **fictifs**,
destinés uniquement à la démonstration et aux tests — ne jamais y saisir de données réelles.

## Tests

### Backend

```bash
cd apps/api
pytest -q                          # unitaires (aucune DB requise) + intégration (skip si pas de DB)
pytest --cov=app --cov-report=term-missing
```

Les tests d'intégration (`tests/test_integration_*`) nécessitent PostgreSQL + pgvector
(`docker compose up -d db`) ; ils sont automatiquement ignorés (skip) sinon plutôt que d'échouer.

### Frontend

```bash
cd apps/web
npm run typecheck
npm run lint
npm run test            # Vitest (unitaires + composants)
npm run build            # build de production (échoue sur toute erreur TS/ESLint bloquante)
npm run e2e               # Playwright — nécessite la stack complète démarrée (docker compose up)
```

## Base de connaissances : acquisition documentaire

Voir [docs/knowledge-base/](docs/knowledge-base/architecture.md) pour le détail complet
(taxonomies vestibulaire/neurologie/musculosquelettique, catalogue de requêtes, dédoublonnage,
reprise après interruption). Résumé des commandes usuelles, depuis `apps/api` :

**1. Ajouter une clé NCBI (optionnel mais recommandé)** — relève le débit autorisé de 3 à 10
requêtes/s sur PubMed :

```bash
# .env
NCBI_API_KEY=votre_cle          # https://www.ncbi.nlm.nih.gov/account/settings/ > API Key Management
NCBI_CONTACT_EMAIL=vous@exemple.fr
```

**2. Lancer une recherche vestibulaire** (axe prioritaire n°1) :

```bash
python -m app.source_acquisition.run --specialty vestibular
```

**3. Lancer une recherche neurologique** (axe prioritaire n°2) :

```bash
python -m app.source_acquisition.run --specialty neurology
```

Spécialités disponibles : `vestibular`, `neurology`, `musculoskeletal`, `all`. Chaque exécution
n'affecte que des **candidats** (statut `clinical_review`) — jamais indexés automatiquement.

**4. Consulter les candidats** : `/admin/sources/discover` (interface) ou directement en base
(`SELECT * FROM knowledge_documents WHERE status = 'clinical_review'`).

**5. Valider une source** (rend le document utilisable par le RAG) :

```bash
curl -X POST http://localhost:8000/admin/documents/{id}/validate -H "Cookie: <session admin>"
```

**6. Importer un enregistrement PEDro/DiTA** (saisie manuelle, aucun scraping) :

```bash
curl -X POST http://localhost:8000/admin/sources/import/pedro \
  -H "Content-Type: application/json" \
  -d '{"pedro_id": "...", "source_id": "...", "title": "...", "specialty": "vestibular", "url": "https://pedro.org.au/..."}'
```

**7. Vérifier les doublons** : automatique à chaque exécution du CLI (`app.services.dedup`) — un
article déjà connu (DOI/PMID/PMCID/PEDro/titre) ne crée jamais un second document.

**8. Vérifier les rétractations** :

```bash
python -m app.source_acquisition.check_retractions
```

**9. Mettre à jour le corpus** (détecte les dérives de métadonnées, ex. titre corrigé) :

```bash
python -m app.source_acquisition.check_updates
```

**10. Consulter la couverture documentaire** (par sujet, jamais une évaluation clinique) :

```bash
python -m app.source_acquisition.coverage --specialty vestibular
```

## Fournisseurs LLM / embeddings

L'abstraction se trouve dans `apps/api/app/llm/` (`base.py` définit l'interface
`LLMProvider.generate()`/`.stream()`, `factory.py` sélectionne l'implémentation active à partir
de `LLM_PROVIDER`) et `apps/api/app/rag/embeddings.py` pour les embeddings. Par défaut
(`LLM_PROVIDER=mock`, `EMBEDDING_PROVIDER=mock`), aucune clé API n'est nécessaire : le pipeline
complet (recherche, citations, abstention, vérification, garde-fous) est exercable de bout en
bout avec des réponses déterministes non cliniques, clairement identifiées comme mock dans le
code.

**Groq est le moteur conversationnel principal de KinéAssist** (console.groq.com, inscription par
e-mail, sans association à un projet Google Cloud ni moyen de paiement pour son palier gratuit au
moment de l'écriture — à revérifier à l'inscription) :

```bash
# .env
LLM_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
GROQ_TEMPERATURE=0.2
GROQ_MAX_COMPLETION_TOKENS=2000
GROQ_REASONING_EFFORT=low
```

`GROQ_REASONING_EFFORT=low` : testé en conditions réelles avec `openai/gpt-oss-120b`, un effort
de raisonnement plus élevé (`medium`/`high`) consomme régulièrement tout le budget de tokens en
raisonnement interne avant de produire le moindre texte visible (réponse vide) sur un compte au
palier "on_demand" (8000 tokens/minute) — à réévaluer uniquement avec un palier Groq plus large.

`GROQ_API_KEY` n'est lue que côté FastAPI (`app/config.py`) — elle n'est jamais envoyée au
frontend. Le modèle n'est jamais codé en dur : toujours lu via `settings.groq_model`. Si le
modèle configuré est indisponible sur le compte, l'erreur Groq est répercutée telle quelle
(jamais de bascule silencieuse vers un autre modèle).

Anthropic (nécessite un moyen de paiement, facturation à l'usage) et Google Gemini
(aistudio.google.com) restent disponibles comme fournisseurs alternatifs :

```bash
# .env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-sonnet-5
```

```bash
# .env
LLM_PROVIDER=gemini
GEMINI_API_KEY=...
LLM_MODEL=gemini-2.0-flash
```

Le fournisseur d'embeddings mock (hash déterministe) ne capture aucune sémantique réelle : pour
une pertinence de recherche exploitable en production, implémentez `EmbeddingProvider` avec un
vrai modèle d'embeddings et branchez-le dans `get_embedding_provider()`.

## Documentation complémentaire

- [docs/architecture.md](docs/architecture.md) — composants, schéma de données, choix techniques
- [docs/rag-pipeline.md](docs/rag-pipeline.md) — pipeline RAG anti-hallucination détaillé
- [docs/evidence-sources.md](docs/evidence-sources.md) — hiérarchie des sources, provenance,
  clients PubMed/Crossref, intégrité scientifique (rétractations, citations vérifiables)
- [docs/knowledge-base/](docs/knowledge-base/architecture.md) — infrastructure d'acquisition à
  grande échelle : taxonomies vestibulaire/neurologie/musculosquelettique, catalogue de
  requêtes, connecteur Europe PMC, import PEDro/DiTA, dédoublonnage, reprise après interruption
- [docs/security.md](docs/security.md) — mesures de sécurité applicative
- [docs/deployment.md](docs/deployment.md) — déploiement, variables d'environnement, sauvegardes
- [compliance/](compliance/) — finalité, flux de données, modèle de menace, plan d'évaluation
  clinique, points à faire vérifier par un juriste / spécialiste des dispositifs médicaux

## Limites connues du MVP

- **Fournisseurs mock par défaut** : sans clé API réelle, les réponses générées ne sont pas
  cliniquement fondées (texte de démonstration explicite) et les embeddings ne capturent aucune
  sémantique. Le pipeline (recherche hybride, citations, abstention, vérification, drapeaux
  rouges) est néanmoins pleinement fonctionnel avec ces mocks.
- **Drapeaux rouges** : les règles de `app/safety/red_flags.py` sont un point de départ
  déterministe documenté dans le code ; elles doivent être revues et validées par des
  kinésithérapeutes/médecins référents avant toute utilisation clinique réelle (voir
  l'avertissement en tête de ce fichier).
- **Vérification des affirmations** : réalisée par recouvrement lexical déterministe (pas d'appel
  LLM supplémentaire dans le MVP) — voir `app/rag/verification.py` pour les seuils et la logique.
- **OCR** : les PDF scannés sont détectés (avertissement affiché à l'administrateur) mais aucun
  moteur OCR n'est branché dans le MVP.
- **Vérification MIME** : l'ingestion documentaire s'appuie sur l'extension de fichier, pas sur un
  sniffing de contenu binaire (pas de dépendance `libmagic`).
- **Tests d'intégration** : nécessitent PostgreSQL + pgvector (via Docker **ou** l'installation
  locale décrite ci-dessus) ; ils ont été exécutés avec succès contre une instance locale pendant
  le développement (54+ tests, y compris les scénarios d'intégration).
- **Tests e2e (Playwright)** : nécessitent la stack complète démarrée (`npm run e2e`), non exécutés
  automatiquement dans cet environnement de génération.
- **Vérification RPPS** : volontairement non implémentée au MVP (validation manuelle uniquement),
  l'architecture prépare son ajout ultérieur (champs `rpps_number` / `rpps_verified` sur `User`).
- **Sources externes (PubMed/Crossref)** : les clients `app/sources/pubmed` et
  `app/sources/crossref` effectuent de vrais appels réseau (vérifiés pendant le développement) et
  ne sont utilisés que côté administrateur (découverte/import documentaire), jamais pendant une
  conversation clinique. PEDro, Cochrane (accès direct) et ClinicalTrials.gov ne sont pas
  connectés dans ce MVP — voir [docs/evidence-sources.md](docs/evidence-sources.md).

Ce produit ne prétend garantir ni un diagnostic exact, ni l'absence totale d'hallucination : il
réduit les risques par récupération contrôlée, citations vérifiables, vérification post-génération,
abstention préférée à la spéculation, et supervision humaine constante — voir
[compliance/](compliance/) pour le détail.
