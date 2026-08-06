# Déployer KinéAssist : Netlify + Render + Neon

Netlify seul ne suffit pas pour toute la stack : il héberge très bien le frontend Next.js, mais
pas un serveur Python long-running avec streaming (FastAPI) ni une base PostgreSQL. Ce guide
combine trois services, chacun avec une offre gratuite suffisante pour une démo :

| Service | Rôle | Offre gratuite |
|---|---|---|
| [Netlify](https://netlify.com) | Frontend Next.js | Oui |
| [Render](https://render.com) | API FastAPI (Docker) | Oui (le service se met en veille après inactivité — premier appel plus lent) |
| [Neon](https://neon.tech) | PostgreSQL + pgvector | Oui |

Les étapes **1 à 3** nécessitent de créer des comptes — c'est à toi de les faire (identifiants,
paiement éventuel). Je peux préparer/pousser le code et te donner les valeurs exactes à saisir à
chaque étape, mais pas créer les comptes à ta place.

## 0. Pousser le code sur GitHub

Netlify et Render déploient depuis un dépôt Git. Si tu n'as pas encore de dépôt GitHub pour ce
projet :

1. Crée un dépôt **vide** sur [github.com/new](https://github.com/new) (ne coche aucune option
   d'initialisation — pas de README, pas de `.gitignore`, pour éviter un conflit).
2. Donne-moi l'URL du dépôt (ex. `https://github.com/ton-compte/kineassist.git`) et je pousse le
   code pour toi.

## 1. Neon (PostgreSQL + pgvector)

1. Crée un compte sur [neon.tech](https://neon.tech) et un nouveau projet (région proche de toi).
2. Dans l'éditeur SQL du projet, exécute :
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
3. Copie la **chaîne de connexion** (Connection string) fournie par Neon — tu en auras besoin
   deux fois à l'étape suivante (version `asyncpg` et version `psycopg`).

## 2. Render (API FastAPI)

1. Crée un compte sur [render.com](https://render.com), connecte ton dépôt GitHub.
2. « New + » → « Web Service » → sélectionne le dépôt → **Root Directory** : `apps/api` →
   Render détecte automatiquement le `Dockerfile`.
3. Renseigne les variables d'environnement (Render → Environment) :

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

4. **Start Command** (remplace celle par défaut du Dockerfile pour appliquer les migrations
   avant de démarrer) :
   ```
   sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 10000"
   ```
   (Render impose le port `10000` par défaut — ou lis `$PORT` : `--port $PORT`.)
5. Déploie. Note l'URL Render obtenue (ex. `https://kineassist-api.onrender.com`).
6. Charge les comptes de démo une fois déployé (Render → Shell) :
   ```
   python -m scripts.seed_demo
   ```

## 3. Netlify (frontend)

1. Crée un compte sur [netlify.com](https://netlify.com), « Add new site » → « Import an
   existing project » → sélectionne le dépôt GitHub.
2. Netlify doit lire `netlify.toml` à la racine (déjà présent dans le dépôt : base
   `apps/web`, plugin Next.js). Vérifie que le champ « Base directory » affiche `apps/web`.
3. Variables d'environnement (Netlify → Site settings → Environment variables) :

   | Variable | Valeur |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | L'URL Render obtenue à l'étape 2 (ex. `https://kineassist-api.onrender.com`) |

4. Déploie. Note l'URL Netlify obtenue (ex. `https://kineassist.netlify.app`).
5. **Reviens sur Render** et mets à jour `CORS_ORIGINS` avec cette URL exacte (redéploie le
   service Render pour appliquer le changement).

## 4. Vérification

- Ouvre l'URL Netlify, connecte-toi avec `kine.demo@example.com` / `demodemodemo1`.
- Si la connexion échoue silencieusement : vérifie dans la console navigateur (F12) qu'il n'y a
  pas d'erreur CORS (→ `CORS_ORIGINS` sur Render doit correspondre exactement à l'URL Netlify,
  sans slash final) ni de cookie refusé (→ `COOKIE_SAMESITE=none` et `COOKIE_SECURE=true` sur
  Render, obligatoires ensemble en HTTPS cross-domain).
- Le premier appel peut être lent (10-50s) : l'offre gratuite Render met le service en veille
  après une période d'inactivité.

## Limites de cette configuration démo

- Comptes gratuits : services mis en veille (Render), quotas de calcul (Neon) — adapté à une
  démonstration, pas à un usage clinique réel avec plusieurs utilisateurs simultanés.
- `LLM_PROVIDER=mock` par défaut : les réponses ne sont pas cliniquement fondées tant qu'un
  vrai fournisseur n'est pas configuré (voir [README](../README.md#fournisseurs-llm--embeddings)).
- Aucune sauvegarde automatisée n'est configurée sur l'offre gratuite Neon au-delà de sa
  rétention par défaut.
