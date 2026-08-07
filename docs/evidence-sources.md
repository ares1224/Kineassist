# Sources documentaires et provenance

Complète [rag-pipeline.md](rag-pipeline.md) : documente spécifiquement la hiérarchie des
sources, le pipeline d'acquisition/validation, et l'intégrité scientifique (rétractations,
citations vérifiables).

> Pour l'infrastructure d'acquisition à grande échelle (taxonomies, catalogue de requêtes,
> connecteur Europe PMC, import PEDro/DiTA, dédoublonnage, reprise après interruption), voir
> [docs/knowledge-base/](knowledge-base/architecture.md) — ce document-ci reste la référence
> pour la hiérarchie des sources et le pipeline de validation eux-mêmes.

## Hiérarchie des sources

Chaque document porte un `source_priority` (`app.models.knowledge.SourcePriorityLevel`),
indépendant de `evidence_level` (force méthodologique de l'étude elle-même) :

| Niveau | Type | Exemples |
|---|---|---|
| A — Institutionnel | Recommandations officielles | HAS, OMS, NICE, ANSM, INCa, Santé publique France |
| B — Synthèse de preuves | Revues systématiques, méta-analyses | Cochrane, revues indexées PubMed/MEDLINE |
| C — Spécialisé physiothérapie | Sociétés savantes de kinésithérapie | PEDro, APTA, JOSPT, KNGF, Chartered Society of Physiotherapy |
| D — Étude individuelle | Essais et études isolés | RCT, cohortes, cas-témoins |
| E — Consensus / expert | Avis d'experts | Utilisable seulement en l'absence de preuve supérieure, toujours étiqueté comme tel |

La hiérarchie oriente la présentation, jamais un tri automatique aveugle : l'applicabilité
clinique (population, territoire, date) prime sur le rang théorique (section 13).

## Pipeline d'acquisition et de validation

```mermaid
flowchart LR
    A[Recherche PubMed\nadmin uniquement] --> B[Liste de candidats\naucune indexation auto]
    B -->|admin choisit| C["ingest_pubmed_article()\nrésumé indexé, jamais le texte intégral"]
    C --> D["status = clinical_review\n(ou retracted si détecté)"]
    D -->|admin valide| E["status = validated\nutilisable en génération"]
    D -->|admin rejette| F[reste hors génération]
```

- **Découverte** : `POST /admin/sources/discover/pubmed` interroge l'API NCBI E-utilities
  (`app/sources/pubmed/client.py`) et retourne une liste de candidats — rien n'est jamais
  indexé automatiquement.
- **Import** : `POST /admin/sources/import/pubmed` (`app/services/ingestion.py#ingest_pubmed_article`)
  récupère les métadonnées complètes d'un PMID, crée un `KnowledgeDocument` au statut
  `clinical_review` (ou directement `retracted` si une rétractation est détectée dans les
  métadonnées PubMed elles-mêmes) et un enregistrement `SourceProvenance` associé. **Seul le
  résumé (abstract) est indexé** — jamais le texte intégral, dont les droits ne sont pas
  vérifiés à cette étape (section 30).
- **Validation** : un administrateur doit explicitement faire passer le document à
  `validated` (`POST /admin/documents/{id}/validate`, réutilise le flux existant) avant qu'il
  ne devienne éligible à la génération.
- **Éligibilité en génération** (`app.rag.retrieval.hybrid_search`) : un document n'est
  utilisable que si `status IN (validated, indexed)` **ET** `is_retracted = false` **ET**
  `is_active = true` — filtre non contournable, vérifié par des tests d'intégration
  (`tests/test_integration_source_provenance.py`).

## Clients de sources externes

| Client | Fichier | Usage |
|---|---|---|
| PubMed / NCBI E-utilities | `app/sources/pubmed/client.py` | Recherche (`esearch`) et métadonnées complètes (`efetch`, XML) — détecte les rétractations via `PublicationType` et `CommentsCorrectionsList` |
| Crossref | `app/sources/crossref/client.py` | Vérification d'existence et de métadonnées d'un DOI avant validation |

Les deux clients :
- utilisent `truststore` pour la validation TLS via le magasin de certificats du système
  d'exploitation (`app/sources/http_client.py`) — certaines chaînes de certificats valides ne
  sont pas reconnues par le seul bundle `certifi` sur certains postes Windows ;
- respectent une limitation de débit minimale (`app/sources/rate_limit.py`) ;
- mettent en cache les réponses en mémoire process (`app/sources/cache.py`) ;
- sont testés avec des réponses HTTP simulées (`httpx.MockTransport`), sans dépendance
  réseau dans la suite de tests automatisée.

Ces deux intégrations ont été vérifiées avec de vrais appels réseau pendant le
développement (recherche PubMed réelle, vérification Crossref réelle, import bout-en-bout
dans la base de données locale) — voir l'historique de session pour le détail des commandes.

## Europe PMC, PEDro, DiTA

- **Europe PMC** : connecteur complet (`app/sources/europe_pmc/`), même politique que PubMed
  (résumé seul indexé, jamais le texte intégral même en accès ouvert détecté). Voir
  [knowledge-base/architecture.md](knowledge-base/architecture.md).
- **PEDro / DiTA** : n'exposent pas d'API publique équivalente à NCBI E-utilities — import
  **contrôlé** (saisie administrateur à partir de la notice consultée, aucun scraping) via
  `POST /admin/sources/import/pedro` et `/import/dita`. Le score PEDro saisi n'est jamais
  recalculé.
- **Google Scholar** : le cahier des charges l'exclut explicitement d'une intégration
  automatisée (pas d'API officielle stable) — reste un outil de découverte manuelle pour
  l'administrateur, qui doit ensuite retrouver la publication via DOI/PMID/Crossref avant import.
- **Cochrane** : les revues Cochrane sont indexées dans PubMed/Europe PMC et donc déjà
  partiellement couvertes (elles y apparaissent comme `Publication Type: Review`) ; un accès
  direct à l'API Cochrane Library nécessiterait un accord d'accès séparé, non réalisé ici.
- **ClinicalTrials.gov** : non branché ; à n'utiliser en tout état de cause que pour vérifier
  l'existence/le statut d'un essai, jamais comme preuve d'efficacité (section 7).

## Citations vérifiables et affirmations fabriquées

- Le LLM cite les passages fournis par leur numéro (`[1]`, `[2]`...). Après génération,
  `app.rag.verification.verify_answer` découpe la réponse en phrases et vérifie, pour
  chacune, que tout numéro cité **correspond réellement à un passage transmis** — un numéro
  hors bornes (source fabriquée) place la phrase au statut `citation_manquante` et la fait
  supprimer par `strip_unsupported_claims`, exactement comme une affirmation non soutenue
  (voir `tests/test_verification.py::test_citation_referencing_nonexistent_passage_is_rejected`).
- Chaque citation effectivement affichée est journalisée dans `citation_records`
  (document, chunk, numéro affiché — jamais le texte de l'affirmation).
- Des métriques agrégées de vérification (`claim_verifications`) sont journalisées par
  message : nombre d'affirmations soutenues/partiellement soutenues/non soutenues/
  contredites/à citation manquante — jamais le texte des affirmations elles-mêmes, conforme à
  la politique de minimisation déjà appliquée à `retrieval_events`/`safety_events`.

## Ce qui reste à faire avant un usage en production

- Interface admin de revue clinique dédiée (`/admin/documents/[id]/validation` du cahier des
  charges) — le MVP réutilise la page de détail document existante et le flux
  validate/archive déjà en place, sans écran de revue structuré supplémentaire.
- Tableau de couverture par pathologie (`/admin/knowledge/coverage`, section 30) — non construit ;
  la couverture doit pour l'instant être estimée par requête SQL directe ou via les compteurs
  affichés par `python -m app.source_acquisition.run`.
- Planification automatique (cron) des commandes `run`/`check_retractions`/`check_updates` —
  existent comme commandes CLI manuelles (voir
  [knowledge-base/acquisition-pipeline.md](knowledge-base/acquisition-pipeline.md)) mais aucun
  ordonnanceur ne les déclenche encore seul sur une base hebdomadaire/mensuelle.
- Correspondance termes MeSH / synonymes multilingues pour la recherche (section 17).
- Gestion bilingue de l'affichage (texte original + traduction identifiée, section 29).
- Connecteur Cochrane Library / ClinicalTrials.gov dédié (voir ci-dessus).
