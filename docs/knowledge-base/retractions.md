# Rétractations et intégrité scientifique

## Détection à l'import

`app.sources.pubmed.normalize.parse_pubmed_article` détecte une rétractation à partir de :

- `PublicationType = "Retracted Publication"` ;
- `CommentsCorrectionsList[@RefType='RetractionIn']` (PMID de la notice de rétractation).

Un article détecté comme rétracté **dès l'import** est créé au statut `retracted` directement
(`ingest_pubmed_article`) et n'est jamais chunké/indexé.

## Vérification périodique

```bash
python -m app.source_acquisition.check_retractions
```

Parcourt tous les documents ayant un PMID et `is_retracted=False`, re-fetch leurs métadonnées
PubMed par lots de 50, et pour toute rétractation nouvellement détectée :

- `KnowledgeDocument.is_retracted = True` (exclusion immédiate du RAG, filtre non contournable
  dans `app.rag.retrieval`) ;
- une ligne `DocumentRetraction` est créée (`detected_at`, `source_of_detection`,
  `retraction_notice_url` si disponible) ;
- `last_checked_at` est mis à jour.

À planifier mensuellement selon le cahier des charges (section 27) — aucun ordonnanceur
automatique n'est branché dans ce dépôt, la commande doit être relancée manuellement ou via une
tâche planifiée du système d'exploitation (voir README).

## Ce qui n'est pas couvert

- Détection des « expressions of concern » et errata distincts d'une rétractation complète (le
  modèle `document_retractions` existe et pourrait les accueillir, mais `check_retractions.py`
  ne vérifie aujourd'hui que le statut de rétractation lui-même, pas ces statuts intermédiaires).
- Vérification de rétractation pour les documents sans PMID (import PEDro/DiTA sans DOI/PMID
  associé, ou documents importés manuellement) — hors du champ de `check_retractions.py`.
