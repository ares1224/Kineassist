# Déployer KinéAssist : Vercel + Koyeb + Neon

Un seul hébergeur ne suffit pas pour toute la stack : il faut un hébergeur pour le frontend
Next.js, un pour un serveur Python long-running avec streaming (FastAPI), et une base
PostgreSQL. Ce guide combine trois services, chacun avec une offre gratuite sans carte
bancaire requise :

| Service | Rôle | Offre gratuite |
|---|---|---|
| [Vercel](https://vercel.com) | Frontend Next.js | Oui — créé par l'équipe Next.js, zéro configuration |
| [Koyeb](https://koyeb.com) | API FastAPI (Docker) | Oui — 1 instance « Free » permanente, pas de carte requise |
| [Neon](https://neon.tech) | PostgreSQL + pgvector | Oui |

> Remplace un guide précédent basé sur Netlify — Vercel est le choix le plus direct pour un
> projet Next.js (même équipe, détection automatique du framework, aucun fichier de
> configuration à maintenir dans le dépôt).

Les étapes **1 à 3** nécessitent de créer des comptes — c'est à toi de les faire. Je peux
préparer/pousser le code et te donner les valeurs exactes à saisir à chaque étape.

## 0. Le code est déjà sur GitHub

https://github.com/ares1224/Kineassist — Vercel et Koyeb déploient depuis ce dépôt.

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
   | `CORS_ORIGINS` | L'URL Vercel une fois connue (étape 3), ex. `https://kineassist.vercel.app` |
   | `ENVIRONMENT` | `production` |
   | `LLM_PROVIDER` | `mock` (ou `groq`/`anthropic` + la clé API correspondante pour de vraies réponses) |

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

## 3. Vercel (frontend)

1. Crée un compte sur [vercel.com](https://vercel.com) (connexion via GitHub la plus simple).
2. « Add New... » → « Project » → sélectionne le dépôt `ares1224/Kineassist`.
3. Vercel détecte Next.js automatiquement. Un seul réglage à corriger, car le projet est un
   monorepo :
   - **Root Directory** : clique « Edit » à côté du champ et choisis `apps/web`.
   - Le reste (Framework Preset : Next.js, Build Command, Output Directory) n'a pas besoin
     d'être modifié — Vercel les détecte correctement pour Next.js.
4. Variables d'environnement (section Environment Variables, avant le premier déploiement ou
   ensuite dans Project Settings → Environment Variables) :

   | Variable | Valeur |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | L'URL Koyeb obtenue à l'étape 2 (ex. `https://kineassist-ares1224.koyeb.app`) |

5. Déploie (« Deploy »). Note l'URL Vercel obtenue (ex. `https://kineassist.vercel.app`).
6. **Reviens sur Koyeb** et mets à jour `CORS_ORIGINS` avec cette URL exacte (redéploie le
   service pour appliquer le changement).

### Si tu changes `NEXT_PUBLIC_API_URL` plus tard

Comme pour n'importe quel hébergeur, une variable `NEXT_PUBLIC_*` est intégrée au code au
moment du build : la modifier dans les réglages Vercel ne suffit pas. Après l'avoir changée,
va dans l'onglet **Deployments**, ouvre le dernier déploiement et clique **Redeploy** (ou repousse
un commit) pour qu'elle soit prise en compte.

## 4. Vérification

- Ouvre l'URL Vercel, connecte-toi avec `kine.demo@example.com` / `demodemodemo1`.
- Si la connexion échoue silencieusement : vérifie dans la console navigateur (F12) qu'il n'y a
  pas d'erreur CORS (→ `CORS_ORIGINS` sur Koyeb doit correspondre exactement à l'URL Vercel,
  sans slash final) ni de cookie refusé (→ `COOKIE_SAMESITE=none` et `COOKIE_SECURE=true` sur
  Koyeb, obligatoires ensemble en HTTPS cross-domain).

## Limites de cette configuration démo

- Comptes gratuits : quotas de calcul/instance limités (Koyeb, Neon, Vercel) — adapté à une
  démonstration, pas à un usage clinique réel avec plusieurs utilisateurs simultanés.
- `LLM_PROVIDER=mock` par défaut : les réponses ne sont pas cliniquement fondées tant qu'un
  vrai fournisseur n'est pas configuré (voir [README](../README.md#fournisseurs-llm--embeddings)).
- Aucune sauvegarde automatisée n'est configurée sur l'offre gratuite Neon au-delà de sa
  rétention par défaut.
- Les politiques d'offre gratuite des hébergeurs changent régulièrement — si Koyeb modifie la
  sienne, les alternatives à réévaluer sont Fly.io (carte requise) ou un petit VPS.
