# Déploiement

## Variables d'environnement

Voir [.env.example](../.env.example) pour la liste complète et commentée. Points d'attention pour
un déploiement réel :

| Variable | Production |
|---|---|
| `JWT_SECRET_KEY` | Secret fort et unique, jamais celui du dépôt/exemple |
| `COOKIE_SECURE` | `true` (nécessite HTTPS) |
| `COOKIE_DOMAIN` | Domaine réel de l'application |
| `CORS_ORIGINS` | Uniquement l'origine réelle du frontend |
| `LLM_PROVIDER` / `ANTHROPIC_API_KEY` | Fournisseur réel, clé stockée dans un gestionnaire de secrets (jamais en clair dans un fichier versionné) |
| `EMBEDDING_PROVIDER` | Fournisseur réel avant toute mise en production (le mock ne capture aucune sémantique) |
| `DATABASE_URL` / `DATABASE_URL_SYNC` | Instance PostgreSQL managée avec `pgvector` installé |
| `CONVERSATION_RETENTION_DAYS` | Selon la politique de rétention validée (voir `compliance/`) |

## Docker Compose (référence)

`docker-compose.yml` démarre : `db` (PostgreSQL 16 + pgvector, image `pgvector/pgvector:pg16`),
`redis` (optionnel, cache/rate-limiting futur), `api` (applique les migrations puis lance
`uvicorn`), `web` (build Next.js en mode production).

```bash
docker compose up --build -d
docker compose logs -f api web
```

## Migrations

```bash
# Nouvelle migration après modification des modèles :
cd apps/api
alembic revision -m "description"
alembic upgrade head
```

## Sauvegardes

Le MVP ne fournit pas de script de sauvegarde automatisé. Recommandations pour la production :

- Sauvegardes PostgreSQL régulières, **chiffrées au repos et en transit**, avec test de restauration
  périodique.
- Le contenu clinique conservé étant déjà anonymisé, une fuite de sauvegarde reste un incident de
  sécurité sérieux (identité des kinésithérapeutes, base documentaire) mais pas une fuite de
  données de santé identifiantes de patients — à valider malgré tout avec un DPO (voir
  `compliance/`).

## Purge automatique

`CONVERSATION_RETENTION_DAYS` définit la durée cible de conservation des conversations. Le MVP
expose la suppression manuelle (par conversation et par compte) ; une tâche planifiée de purge
automatique (ex. job cron appelant une requête de suppression des conversations plus anciennes que
la rétention configurée) reste à implémenter avant mise en production — voir
`compliance/data-flows.md`.

## Observabilité

Voir `app/core/logging.py` : les logs applicatifs ne contiennent que des identifiants techniques.
Pour la production, brancher ces logs sur une solution auto-hébergée ou un service dont le contrat
garantit l'absence d'envoi de contenu clinique à un tiers (section 21 du cahier des charges).
