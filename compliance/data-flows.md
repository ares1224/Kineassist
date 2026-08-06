# Flux de données

## Flux d'un message de conversation

```mermaid
sequenceDiagram
    participant U as Kinésithérapeute (navigateur)
    participant API as API FastAPI
    participant PII as Anonymiseur
    participant SAFE as Moteur de sécurité
    participant DB as PostgreSQL
    participant LLM as Fournisseur LLM

    U->>API: POST /conversations/{id}/messages (texte brut, en mémoire uniquement)
    API->>PII: anonymize(texte brut)
    alt Risque élevé détecté
        PII-->>API: blocked=true (aucune version exploitable)
        API-->>U: 422 — message non envoyé, non stocké, reformulation demandée
    else Risque none/low/medium
        PII-->>API: texte nettoyé (balises de remplacement)
        API->>DB: stocke le message UTILISATEUR nettoyé uniquement
        API->>SAFE: screen_text(texte nettoyé)
        alt Drapeau rouge détecté
            SAFE-->>API: catégorie + confiance
            API->>DB: safety_events (catégorie, confiance — jamais de texte)
            API-->>U: réponse de sécurité prioritaire (pas d'appel LLM)
        else Pas de drapeau rouge
            API->>DB: recherche hybride (documents validated uniquement)
            API->>LLM: prompt (historique nettoyé + question + passages numérotés)
            LLM-->>API: réponse en flux (SSE)
            API->>API: vérification des affirmations, suppression des non-soutenues
            API->>DB: stocke le message ASSISTANT final + retrieval_events (métriques)
            API-->>U: flux + citations + niveau de documentation
        end
    end
```

**Le texte brut n'existe qu'en mémoire process, jamais journalisé, jamais persisté** — voir
`apps/api/app/pii/detector.py` (aucun `log`, aucune exception ne renvoie le texte original) et
`apps/api/app/core/logging.py` (n'accepte que des identifiants techniques).

## Flux d'ingestion documentaire

```mermaid
sequenceDiagram
    participant A as Administrateur
    participant API as API (admin)
    participant EX as Extraction (app/rag/extraction.py)
    participant CH as Chunking (app/rag/chunking.py)
    participant EMB as Fournisseur d'embeddings
    participant DB as PostgreSQL

    A->>API: POST /admin/documents (fichier + métadonnées)
    API->>EX: extraction selon le type (txt/md/html/pdf)
    EX-->>API: texte Markdown + avertissement éventuel (ex. PDF scanné)
    API->>CH: découpage hiérarchique (~500-900 tokens, pages/sections conservées)
    API->>EMB: embeddings des chunks
    API->>DB: document (statut draft) + chunks (jamais utilisés en génération tant que draft)
    Note over A,DB: Un administrateur doit valider explicitement (statut → validated)
```

Aucune donnée n'est aspirée automatiquement depuis le Web ouvert ; seuls les imports manuels
(fichier, URL de recommandation publique, ou recherche PubMed explicitement lancée par un
administrateur) alimentent la base — conformément à la section 7 du cahier des charges. Le module
`app/sources/pubmed` interroge l'API publique NCBI E-utilities (et `app/sources/crossref` l'API
Crossref) **uniquement sur déclenchement explicite d'un administrateur** depuis l'interface
`/admin/sources/discover` — jamais automatiquement, jamais pendant une conversation clinique, et
ces appels ne transmettent que des termes de recherche bibliographique choisis par
l'administrateur (aucune donnée de conversation, aucune donnée clinique). Voir
[docs/evidence-sources.md](../docs/evidence-sources.md).

## Ce qui n'est jamais envoyé à un service tiers

- Le contenu des conversations n'est **jamais** envoyé à Higgsfield ni à aucun outil de génération
  visuelle/marketing.
- Le contenu clinique n'est **jamais** envoyé à un service analytics tiers ; les seules métriques
  externalisables sont techniques (temps de réponse, erreurs, compteurs — voir
  `docs/security.md#journalisation`).
- Le LLM ne reçoit que : l'historique de conversation déjà anonymisé, la question anonymisée, et
  les passages documentaires sélectionnés (jamais l'intégralité de la base).

## État d'implémentation de la purge automatique

Le champ `CONVERSATION_RETENTION_DAYS` définit la politique cible mais **la tâche planifiée de
purge automatique n'est pas encore implémentée** dans ce MVP (voir
[docs/deployment.md](../docs/deployment.md#purge-automatique)). À implémenter avant mise en
production : job périodique supprimant les conversations dont `updated_at` dépasse la rétention
configurée, exécuté côté serveur (ex. tâche planifiée utilisant Redis/RQ ou un cron applicatif).
