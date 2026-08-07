# Catalogue de requêtes

Source : `apps/api/app/source_acquisition/query_catalog/{vestibular,neurology,musculoskeletal}.yml`,
chargées par `app.source_acquisition.query_catalog.loader`.

## Format d'une entrée

```yaml
- id: vestibular_hypofunction
  title: "Hypofonction vestibulaire (uni- et bilatérale)"
  objective: "Revues et essais sur la rééducation de l'hypofonction vestibulaire périphérique"
  query: >-
    (vestibular hypofunction OR unilateral vestibular hypofunction OR bilateral vestibulopathy)
    AND (rehabilitation OR exercise therapy OR gaze stabilization)
  databases: [pubmed, europe_pmc]
  publication_types: [systematic_review, randomized_controlled_trial, guideline]
  priority: 1
  frequency: weekly
  active: true
```

- `query` : syntaxe PubMed (termes MeSH + booléens) — réutilisée telle quelle pour Europe PMC
  (syntaxe très proche).
- `priority` : 1 = le plus prioritaire. À priorité égale, l'ordre respecte l'axe stratégique
  (vestibulaire > neurologie > musculosquelettique).
- `frequency` : indicatif (`weekly`/`monthly`) — utilisé pour documenter la cadence recommandée ;
  aucun ordonnanceur ne l'exploite encore automatiquement (voir
  [acquisition-pipeline.md](acquisition-pipeline.md)).
- `active` : `false` désactive la requête sans la supprimer (historique conservé).

## Contenu actuel

| Fichier | Requêtes | Exemples de sujets |
|---|---|---|
| `vestibular.yml` | 12 | Rééducation vestibulaire (recommandations), VPPB, hypofonction, migraine vestibulaire/PPPD, névrite vestibulaire, équilibre et chutes, maladie de Ménière, post-commotion, HINTS/syndrome vestibulaire aigu, gériatrie, pédiatrie, classification Bárány Society |
| `neurology.yml` | 10 | AVC, Parkinson, sclérose en plaques, lésion médullaire, traumatisme crânien, marche/équilibre, prévention des chutes, membre supérieur, apprentissage moteur, Guillain-Barré |
| `musculoskeletal.yml` | 10 | Lombalgie, cervicalgie, arthrose du genou, épaule, LCA, entorse de cheville, postopératoire, cardiorespiratoire, gériatrie, retour au sport |

## Ajouter une requête

Ajouter une entrée au fichier YAML de la spécialité concernée — aucune modification de code
n'est nécessaire, le loader (`load_all_queries`) la prend en compte automatiquement à la
prochaine exécution du CLI.

## Modifier la répartition prioritaire

La répartition 50 / 30 / 20 (vestibulaire / neurologie / général, section 2) se pilote via le
champ `priority` de chaque requête et via `--specialty`/`--max-per-query` passés au CLI — aucun
mécanisme de quota strict n'est appliqué automatiquement ; c'est à l'opérateur d'équilibrer les
campagnes (ex. lancer `--specialty vestibular` plus souvent que les autres).
