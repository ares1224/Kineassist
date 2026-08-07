# Mise à jour du corpus

## Commande

```bash
python -m app.source_acquisition.check_updates
```

Parcourt tous les documents ayant un PMID, re-fetch leurs métadonnées PubMed par lots de 50, et :

- met à jour `last_checked_at` pour chaque document vérifié ;
- si le titre renvoyé par PubMed diffère du titre indexé, marque `update_available = True` et
  conserve le titre original dans `original_title` — **le contenu indexé n'est jamais modifié
  automatiquement**, ce n'est qu'un signal pour la revue administrateur.

## Enrichissement progressif du corpus

L'acquisition (`python -m app.source_acquisition.run`) est conçue pour être relancée
régulièrement sans reconstruire la base : le dédoublonnage (section 18) garantit qu'une requête
relancée ne crée pas de doublons pour les articles déjà connus, et la reprise après interruption
(`AcquisitionRun`) garantit qu'une exécution interrompue reprend là où elle s'est arrêtée plutôt
que de tout refaire.

Cadence recommandée (section 27, non automatisée dans ce dépôt — à planifier via le
Planificateur de tâches Windows ou équivalent) :

- Recherche PubMed/Europe PMC : hebdomadaire.
- Vérification des rétractations : mensuelle.
- Vérification des mises à jour de métadonnées : mensuelle.

## Ce que la campagne actuelle ne fait pas

- Elle ne recherche jamais à partir des données d'un patient — uniquement à partir de requêtes
  génériques versionnées dans le [catalogue](query-catalog.md), conformément à la séparation
  stricte entre recherche documentaire et conversation clinique
  (voir [rag-pipeline.md](../rag-pipeline.md)).
- Elle n'active jamais un nouveau document dans le RAG : chaque candidat créé reste au statut
  `clinical_review` jusqu'à validation humaine explicite.
