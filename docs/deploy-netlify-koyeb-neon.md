# Déployer KinéAssist : Netlify + Koyeb + Neon

Netlify seul ne suffit pas pour toute la stack : il héberge très bien le frontend Next.js, mais
pas un serveur Python long-running avec streaming (FastAPI) ni une base PostgreSQL. Ce guide
combine trois services, chacun avec une offre gratuite sans carte bancaire requise :

| Service | Rôle | Offre gratuite |
|---|---|---|
| [Netlify](https://netlify.com) | Frontend Next.js | Oui |
| [Koyeb](https://koyeb.com) | API FastAPI (Docker) | Oui — 1 instance « Free » permanente, pas de carte requise |
| [Neon](https://neon.tech) | PostgreSQL + pgvector | Oui |

> Render a retiré son offre gratuite pour les Web Services fin 2024 (plans payants uniquement,
> ~7$/mois) — Koyeb est l'alternative retenue ici : gratuit en permanence, déploiement Docker
> direct depuis GitHub, aucune carte bancaire à l'inscription (au moment de la rédaction — les
> politiques des hébergeurs changent, vérifie l'offre actuelle lors de l'inscription).

Les étapes **1 à 3** nécessitent de créer des comptes — c'est à toi de les faire. Je peux
préparer/pousser le code et te donner les valeurs exactes à saisir à chaque étape.

## 0. Le code est déjà sur GitHub

https://github.com/ares1224/Kineassist — Netlify et Koyeb déploient depuis ce dépôt.

## 1. Neon (PostgreSQL + pgvector)

1. Crée un compte sur [neon.tech](https://neon.tech) et un nouveau projet (région proche de toi).
2. Dans l'éditeur SQL du projet, exécute :
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
3. Copie la **chaîne de connexion** (Connection string) fournie par Neon — tu en auras besoin
   deux fois (version `asyncpg` pour Koyeb, et localement pour lancer les migrations/le seed).

## 2. Koyeb (API FastAPI)

1. Crée un compte sur [koyeb.com](https://koyeb.com) (connexion via GitHub la plus simple).
2. « Create Web Service » → « GitHub » → sélectionne le dépôt `ares1224/Kineassist`.
3. Configuration du build :
   - **Builder** : Dockerfile
   - **Dockerfile location** : `apps/api/Dockerfile`
   - **Work directory / Build context** : `apps/api`
4. **Instance type** : sélectionne le plan **Free** (Nano/Eco).
5. **Port** : `8000`, protocole HTTP, chemin de vérification de santé : `/health`.
6. Variables d'environnement (section Environment variables) :

   | Variable | Valeur |
   |---|---|
   | `DATABASE_URL` | Ta chaîne Neon, préfixe `postgresql+asyncpg://...` |
   | `DATABASE_URL_SYNC` | Ta chaîne Neon, préfixe `postgresql+psycopg://...` |
   | `JWT_SECRET_KEY` | Génère avec `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
   | `COOKIE_SECURE` | `true` |
   | `COOKIE_SAMESITE` | `none` (frontend et API sur des domaines différents) |
   | `CORS_ORIGINS` | L'URL Netlify une fois connue (étape 3), ex. `https://kineassist.netlify.app` |
   | `ENVIRONMENT` | `production` |
   | `LLM_PROVIDER` | `mock` (ou `anthropic` + `ANTHROPIC_API_KEY` pour de vraies réponses) |

7. **Run command** (remplace la commande par défaut du Dockerfile pour appliquer les migrations
   avant de démarrer) :
   ```
   sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"
   ```
8. Déploie. Note l'URL Koyeb obtenue (ex. `https://kineassist-ares1224.koyeb.app`).

### Charger les comptes de démo

Koyeb n'offre pas de shell interactif aussi simple que Render. Le plus fiable : lance le script
**depuis ta machine locale**, pointé temporairement sur la base Neon de production :

```bash
cd apps/api
DATABASE_URL="postgresql+asyncpg://...ta-chaine-neon..." \
DATABASE_URL_SYNC="postgresql+psycopg://...ta-chaine-neon..." \
.venv/Scripts/python -m scripts.seed_demo
```

## 3. Netlify (frontend)

1. Crée un compte sur [netlify.com](https://netlify.com), « Add new site » → « Import an
   existing project » → sélectionne le dépôt `ares1224/Kineassist`.
2. Netlify doit lire `netlify.toml` à la racine (déjà présent dans le dépôt : base
   `apps/web`, plugin Next.js). Vérifie que le champ « Base directory » affiche `apps/web`.
3. Variables d'environnement (Netlify → Site settings → Environment variables) :

   | Variable | Valeur |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | L'URL Koyeb obtenue à l'étape 2 (ex. `https://kineassist-ares1224.koyeb.app`) |

4. Déploie. Note l'URL Netlify obtenue (ex. `https://kineassist.netlify.app`).
5. **Reviens sur Koyeb** et mets à jour `CORS_ORIGINS` avec cette URL exacte (redéploie le
   service pour appliquer le changement).

## 4. Vérification

- Ouvre l'URL Netlify, connecte-toi avec `kine.demo@example.com` / `demodemodemo1`.
- Si la connexion échoue silencieusement : vérifie dans la console navigateur (F12) qu'il n'y a
  pas d'erreur CORS (→ `CORS_ORIGINS` sur Koyeb doit correspondre exactement à l'URL Netlify,
  sans slash final) ni de cookie refusé (→ `COOKIE_SAMESITE=none` et `COOKIE_SECURE=true` sur
  Koyeb, obligatoires ensemble en HTTPS cross-domain).

## Limites de cette configuration démo

- Comptes gratuits : quotas de calcul/instance limités (Koyeb, Neon) — adapté à une
  démonstration, pas à un usage clinique réel avec plusieurs utilisateurs simultanés.
- `LLM_PROVIDER=mock` par défaut : les réponses ne sont pas cliniquement fondées tant qu'un
  vrai fournisseur n'est pas configuré (voir [README](../README.md#fournisseurs-llm--embeddings)).
- Aucune sauvegarde automatisée n'est configurée sur l'offre gratuite Neon au-delà de sa
  rétention par défaut.
- Les politiques d'offre gratuite des hébergeurs changent régulièrement — si Koyeb modifie la
  sienne, les alternatives à réévaluer sont Fly.io (carte requise) ou un petit VPS.
