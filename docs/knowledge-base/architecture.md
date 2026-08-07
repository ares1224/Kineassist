# Architecture de l'acquisition documentaire

Ce document décrit l'infrastructure qui alimente la base de connaissances utilisée par le RAG
(voir [rag-pipeline.md](../rag-pipeline.md) pour la recherche/génération elle-même, et
[evidence-sources.md](../evidence-sources.md) pour la hiérarchie des sources et le pipeline de
validation document par document).

## Principe général

```text
découverte (PubMed/Europe PMC via catalogue de requêtes, ou import PEDro/DiTA manuel)
  → dédoublonnage (DOI/PMID/PMCID/PEDro/DiTA/titre normalisé)
  → classification taxonomique (mots-clés, jamais le LLM)
  → création d'un candidat (status = clinical_review)
  → validation humaine (admin, /admin/sources/...)
  → status = validated → utilisable par le RAG
```

Aucune étape n'indexe automatiquement un document dans le RAG : `USABLE_IN_RETRIEVAL_STATUSES`
(`app/models/knowledge.py`) exige `validated` ou `indexed`, jamais `clinical_review` ou
`discovered`. Voir [validation-process.md](validation-process.md).

## Modules

| Module | Rôle |
|---|---|
| `app/taxonomy/` | Taxonomies vestibulaire/neurologie/musculosquelettique + classification déterministe par mots-clés (`classify_document`) |
| `app/source_acquisition/query_catalog/` | Catalogue de requêtes versionné (YAML) par spécialité |
| `app/sources/pubmed/` | Client NCBI E-utilities (`esearch`/`efetch`) |
| `app/sources/europe_pmc/` | Client Europe PMC (recherche + métadonnées complètes en un appel) |
| `app/sources/crossref/` | Vérification de DOI |
| `app/services/dedup.py` | Résolution de doublons multi-sources (DOI/PMID/PMCID/PEDro/DiTA/titre) |
| `app/services/ingestion.py` | Création des `KnowledgeDocument`/`KnowledgeChunk` candidats (PubMed, Europe PMC, import manuel PEDro/DiTA) |
| `app/source_acquisition/run.py` | CLI d'acquisition, resumable, ne crée que des candidats |
| `app/source_acquisition/check_retractions.py` | CLI de re-vérification périodique des rétractations |
| `app/source_acquisition/check_updates.py` | CLI de détection de dérive de métadonnées (ex. titre modifié) |
| `app/models/acquisition.py` | `AcquisitionRun` — reprise après interruption |
| `app/models/sources.py` | `ExternalReference`, `TrustedSourceDomain`, `SourceProvenance`, `DocumentRetraction`, `ClaimVerification`, `CitationRecord` |

## Modèle de données ajouté (section « base de connaissances »)

Sur `KnowledgeDocument` (`app/models/knowledge.py`) :

- `subspecialty`, `vestibular_priority`, `mesh_terms`, `keywords`, `discovery_source` —
  classification taxonomique, jamais attribuée par le LLM.
- `full_text_available`, `open_access`, `licence`, `copyright_status` — disponibilité et droits
  réels du contenu indexé (voir [licensing.md](licensing.md)).
- `pmcid`, `dita_id`, `pedro_score`, `original_title` — identifiants et champs spécifiques
  PEDro/DiTA/Europe PMC.

`ExternalReference` (`app/models/sources.py`) : une ligne par (source, identifiant externe) pour
un document — permet qu'un même article retrouvé via PubMed **et** Europe PMC **et** PEDro reste
un seul `KnowledgeDocument` (section 18, voir [source-policy.md](source-policy.md)).

`AcquisitionRun` (`app/models/acquisition.py`) : une ligne par exécution (requête × base
interrogée), avec compteurs et statut (`running`/`completed`/`interrupted`/`failed`) — permet la
reprise après interruption sans tout recommencer (voir
[acquisition-pipeline.md](acquisition-pipeline.md#reprise-après-interruption)).

## Ce qui n'est pas construit

- Ordonnanceur automatique (cron) déclenchant `run`/`check_retractions`/`check_updates` seul —
  ce sont des commandes CLI manuelles pour l'instant (voir README).
- Tableau de couverture par pathologie dans l'administration (`/admin/knowledge/coverage`) — la
  couverture s'observe aujourd'hui via les compteurs affichés par la CLI ou une requête SQL
  directe sur `subspecialty`/`vestibular_priority`.
- Reranker sémantique dédié à la priorisation vestibulaire lors de la recherche RAG (le
  `vestibular_priority` est disponible en base mais n'est pas encore utilisé comme signal de
  reranking, voir `app/rag/fusion.py`).
