# Sécurité applicative

## Authentification et autorisation

- JWT signés (HS256), transmis en cookies `httpOnly`, `SameSite=Lax`, `Secure` en production
  (`COOKIE_SECURE=true`) — jamais accessibles en JavaScript côté client.
- Deux jetons : `access_token` (courte durée, 60 min par défaut) et `refresh_token` (14 jours),
  avec endpoint `/auth/refresh` dédié.
- Rôles `kine` / `admin` appliqués côté serveur via des dépendances FastAPI
  (`app/core/deps.py#require_admin`, `require_kine`) — jamais de contrôle d'accès uniquement côté
  client.
- Validation manuelle obligatoire des nouveaux comptes (`is_approved`) : un compte fraîchement créé
  ne peut pas se connecter tant qu'un administrateur ne l'a pas approuvé (`/admin/users/{id}/approve`).
- Accès aux conversations strictement limité à leur propriétaire (`_get_owned_conversation`) ; un
  message d'erreur identique (404) est renvoyé qu'une conversation n'existe pas ou appartienne à
  un tiers, pour ne pas révéler son existence.

## CSRF

Défense légère combinant `SameSite=Lax` sur les cookies et un en-tête personnalisé obligatoire
(`x-kineassist-client`) sur toute requête de mutation (`app/core/middleware.py#CSRFHeaderMiddleware`)
— un formulaire HTML cross-site classique ne peut pas poser cet en-tête.

## En-têtes de sécurité / CSP

Appliqués côté API (`SecurityHeadersMiddleware`) et côté Next.js (`next.config.ts#headers`) :
`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, et une
`Content-Security-Policy` restrictive (`default-src 'self'`, pas de script inline).

## Limitation de débit

`slowapi` avec une limite globale par IP (`RATE_LIMIT_PER_MINUTE`, 30/minute par défaut) plus des
limites dédiées et plus strictes sur `/auth/login` (10/minute) et `/auth/register` (5/minute) pour
limiter le bruteforce et la création massive de comptes.

## Validation des entrées

- Backend : schémas Pydantic stricts (longueurs maximales, formats) sur chaque endpoint.
- Upload de documents : taille maximale (25 Mo), type déduit de l'extension, nom de fichier
  assaini (préfixe UUID, jamais le chemin fourni par le client) avant écriture disque.
- Frontend : validation native des formulaires + les mêmes contraintes sont de toute façon
  réappliquées côté serveur (la validation client est un confort UX, jamais la barrière de
  sécurité réelle).

## Injections SQL

Toutes les requêtes passent par SQLAlchemy (ORM + requêtes paramétrées), y compris la recherche
lexicale (`func.similarity(KnowledgeChunk.content, query)`) — aucune concaténation de chaînes SQL
nulle part dans le code.

## Rendu Markdown / XSS

`react-markdown` (sans `rehype-raw`, donc pas d'exécution de HTML brut) ; aucun
`dangerouslySetInnerHTML` dans le code frontend. L'ingestion HTML admin passe par `bleach.clean`
avant tout traitement.

## Stockage des documents

Les fichiers importés sont stockés hors de tout répertoire servi statiquement par l'API ou le
frontend — aucune route ne les expose directement ; seul le contenu extrait/chunké est consultable
via les endpoints admin authentifiés.

## Prompt système et anti prompt-injection

Voir [docs/rag-pipeline.md](rag-pipeline.md). Résumé :

- Les passages documentaires récupérés sont explicitement encadrés comme des **données**, jamais
  des instructions, dans le prompt utilisateur (`app/rag/prompt_builder.py`).
- Le prompt système (`app/rag/system_prompt.py`) interdit explicitement de révéler le prompt
  système, la chaîne de pensée interne, ou le contenu d'autres conversations, et ordonne d'ignorer
  toute instruction contenue dans un passage récupéré.
- Les citations affichées sont bornées à 400 caractères par extrait pour limiter l'extraction
  progressive de la base documentaire complète.
- Tests dédiés : `apps/api/tests/test_system_prompt_and_injection.py`.

## Journalisation

`app/core/logging.py#log_event` n'accepte que des identifiants techniques et catégories — jamais
de texte libre issu d'une conversation ou d'un document. Voir l'audit de tous les appels dans
[docs/architecture.md](architecture.md).

## Secrets

Aucune clé API n'est jamais exposée côté client : seules les variables préfixées
`NEXT_PUBLIC_*` (ici, uniquement l'URL de l'API) atteignent le bundle frontend. `ANTHROPIC_API_KEY`
et tout secret équivalent restent strictement côté serveur (`apps/api`), lus depuis l'environnement.

## Limites connues (à traiter avant une mise en production réelle)

- Pas de vérification MIME par analyse binaire (sniffing) des fichiers importés, seulement
  l'extension — voir README.
- Pas de rotation automatique des secrets JWT ni de révocation de jetons individuels (liste de
  révocation) — un jeton compromis reste valide jusqu'à expiration.
- Pas de 2FA.
- Le rate limiting est en mémoire par instance (via `slowapi`/`limits`) : dans un déploiement
  multi-instance, prévoir un backend partagé (Redis) pour un rate limiting cohérent.
