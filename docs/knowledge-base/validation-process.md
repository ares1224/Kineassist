# Processus de validation

## Statuts (cycle de vie complet, `app.models.knowledge.DocumentStatus`)

```text
discovered → metadata_pending → downloaded → parsed → quality_check → clinical_review
  → validated → indexed
  (ou, à tout moment) → rejected | duplicate | retracted | unverifiable | licence_blocked
                       | parsing_failed | outdated | archived
```

Seuls `validated` et `indexed` rendent un document utilisable par le RAG
(`USABLE_IN_RETRIEVAL_STATUSES`) — filtre appliqué systématiquement par
`app.rag.retrieval._apply_eligibility_filters`, avec en plus `is_retracted=false` et
`is_active=true` (non contournable).

L'acquisition automatisée (PubMed/Europe PMC/PEDro/DiTA) crée toujours des documents au statut
`clinical_review` (candidats), jamais directement `validated`.

## Trois niveaux de validation (cahier des charges, section 21)

| Niveau | Vérifie | Statut dans ce dépôt |
|---|---|---|
| Technique | Métadonnées présentes, DOI/PMID valides, absence de doublon, licence enregistrée | Automatisé : dédoublonnage (section 18), vérification DOI via Crossref à l'import PEDro/DiTA |
| Scientifique | Type d'étude, population, intervention, niveau de preuve, cohérence résumé/texte, rétractation | Partiellement automatisé (détection de rétractation, classification taxonomique) ; le reste relève de la revue humaine |
| Clinique | Pertinence pratique, champ de compétence, risques, applicabilité | **Toujours humaine** — aucun mécanisme n'automatise cette étape, conformément à la section 21 |

**La validation clinique finale reste humaine dans tous les cas.** Aucune commande, script ou
job planifié de ce dépôt ne fait passer un document au statut `validated` sans action explicite
d'un administrateur.

## Valider un candidat

```bash
curl -X POST http://localhost:8000/admin/documents/{id}/validate \
  -H "Cookie: <session admin>"
```

Ou via l'interface admin (`/admin/documents/[id]`).

## Extraction assistée par LLM

Le LLM peut aider à proposer une classification, extraire des concepts, identifier population/
intervention/limites, proposer des termes MeSH, repérer des passages importants, produire une
traduction de travail. Toute extraction ainsi produite doit être marquée
`extraction_method = llm_assisted` et `requires_review = true` — **non implémenté dans ce
dépôt** (la classification actuelle est purement déterministe par mots-clés, voir
`app.taxonomy.classify_document`, précisément pour éviter d'avoir à gérer ce cas pour l'instant).
