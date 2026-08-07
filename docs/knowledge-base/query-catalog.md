# Catalogue de requêtes

Source : `apps/api/app/source_acquisition/query_catalog/`, chargées par
`app.source_acquisition.query_catalog.loader`. Deux structures coexistent :

- un fichier unique `<specialty>.yml` (ex. `neurology.yml`, `musculoskeletal.yml`) ;
- un répertoire `<specialty>/` avec plusieurs fichiers thématiques (`vestibular/bppv.yml`,
  `vestibular/pppd.yml`...) — utilisé pour le vestibulaire, l'axe prioritaire n°1, dont le volume
  de requêtes justifie de les séparer par pathologie/test/intervention plutôt que de tout
  empiler dans un seul fichier (section 35 du cahier des charges « base de connaissances »).
  `load_specialty_queries(specialty)` détecte automatiquement laquelle des deux structures
  s'applique.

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

### `vestibular/` (65 requêtes, axe prioritaire n°1)

| Fichier | Sujet |
|---|---|
| `bppv.yml` | VPPB — vue d'ensemble, par canal (postérieur/horizontal/antérieur), mécanisme (canalo-/cupulolithiase), comparaison des manœuvres, récidive, formes multicanalaires/bilatérales, auto-manœuvres |
| `vestibular_hypofunction.yml` | Hypofonction unilatérale/bilatérale, dosage des exercices, pronostic, oscillopsie |
| `vestibular_neuritis.yml` | Névrite vestibulaire, rééducation précoce, diagnostic différentiel vs AVC |
| `acute_vestibular_syndrome.yml` | Syndrome vestibulaire aigu, HINTS, AVC de la circulation postérieure |
| `vestibular_migraine.yml` | Critères diagnostiques, diagnostic différentiel, rééducation |
| `pppd.yml` | Critères Bárány Society, prise en charge multidisciplinaire, facteurs psychologiques |
| `meniere.yml` | Critères diagnostiques, place de la rééducation vestibulaire |
| `bilateral_vestibulopathy.yml` | Critères diagnostiques, rééducation et prévention des chutes |
| `presbyvestibulopathy.yml` | Critères, équilibre/marche/chutes chez la personne âgée |
| `concussion.yml` | Troubles vestibulo-oculaires post-commotionnels, retour au sport, VPPB post-traumatique |
| `central_vestibular.yml` | Repérage clinique des atteintes centrales, ataxies, nystagmus central, SEP |
| `vestibular_tests.yml` | Dix-Hallpike, HIT/vHIT, nystagmus, skew deviation, VEMP, calorique/rotatoire, VNG/posturographie |
| `functional_tests.yml` | DHI, ABC, FGA/DGI, Mini-BESTest/Berg, mCTSIB/TUG/marche, acuité visuelle dynamique |
| `vestibular_rehabilitation.yml` | Principes généraux, habituation, réalité virtuelle, programme à domicile |
| `gaze_stabilization.yml` | Adaptation VOR x1/x2, dosage et progression |
| `balance.yml` | Entraînement de l'équilibre, prévention des chutes |
| `gait.yml` | Marche avec mouvements de tête, environnement complexe |
| `red_flags.yml` | Signes d'alerte généraux, perte auditive soudaine, déficits neurologiques focaux, dissection artérielle cervicale |

### `neurology.yml` (10 requêtes) et `musculoskeletal.yml` (10 requêtes)

Toujours en fichier unique pour l'instant (axes prioritaires n°2 et n°3) — AVC, Parkinson,
sclérose en plaques, lésion médullaire, traumatisme crânien, marche/équilibre, prévention des
chutes, membre supérieur, apprentissage moteur, Guillain-Barré pour la neurologie ; lombalgie,
cervicalgie, arthrose du genou, épaule, LCA, entorse de cheville, postopératoire,
cardiorespiratoire, gériatrie, retour au sport pour le musculosquelettique.

## Ajouter une requête

Ajouter une entrée au fichier YAML de la spécialité concernée — aucune modification de code
n'est nécessaire, le loader (`load_all_queries`) la prend en compte automatiquement à la
prochaine exécution du CLI.

## Modifier la répartition prioritaire

La répartition 50 / 30 / 20 (vestibulaire / neurologie / général, section 2) se pilote via le
champ `priority` de chaque requête et via `--specialty`/`--max-per-query` passés au CLI — aucun
mécanisme de quota strict n'est appliqué automatiquement ; c'est à l'opérateur d'équilibrer les
campagnes (ex. lancer `--specialty vestibular` plus souvent que les autres).
