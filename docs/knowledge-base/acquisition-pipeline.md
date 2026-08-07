# Pipeline d'acquisition

## Commandes CLI

Depuis `apps/api`, environnement virtuel activé :

```bash
python -m app.source_acquisition.run --specialty vestibular
python -m app.source_acquisition.run --specialty neurology --max-per-query 15
python -m app.source_acquisition.run --specialty musculoskeletal
python -m app.source_acquisition.run --specialty all

python -m app.source_acquisition.check_retractions
python -m app.source_acquisition.check_updates
```

`--max-per-query` (défaut 20) limite le nombre de résultats récupérés par requête et par base
interrogée — à ajuster selon le débit toléré par le fournisseur d'embeddings configuré (voir
plus bas).

## Déroulement d'une exécution

Pour chaque requête active du [catalogue](query-catalog.md) correspondant à la spécialité
demandée, et pour chaque base listée dans `databases` (`pubmed`, `europe_pmc`) :

1. **Reprise ou démarrage** (`app.source_acquisition.checkpoint.start_or_resume_run`) — si une
   exécution précédente pour ce couple (requête, base) est restée `running`/`interrupted`/
   `failed`, elle est reprise (compteurs conservés) ; sinon une nouvelle ligne `AcquisitionRun`
   est créée.
2. **Recherche** via le client de la base (`PubMedClient.search_and_fetch` ou
   `EuropePmcClient.search_and_fetch`).
3. **Dédoublonnage** (`app.services.dedup.find_existing_document`) — si l'article est déjà
   connu, seule une `ExternalReference` est ajoutée, aucun second document créé.
4. **Classification** (`app.taxonomy.classify_document`) — spécialité/sous-spécialité/
   `vestibular_priority`, jamais via un LLM. Si aucun terme ne correspond, la spécialité de la
   requête elle-même sert de repli (le catalogue est déjà scopé par spécialité).
5. **Création du candidat** (`ingest_pubmed_article` / `ingest_europe_pmc_article`) — statut
   `clinical_review` (ou `retracted` si une rétractation est détectée dans les métadonnées
   elles-mêmes), résumé seul indexé, jamais le texte intégral.
6. **Commit** après chaque candidat (pas de perte de progrès en cas d'interruption entre deux
   articles).

À la fin de la requête, l'`AcquisitionRun` passe à `completed` (ou `failed` avec le message
d'erreur consigné, sans interrompre le reste de la campagne).

## Reprise après interruption

Une interruption (fermeture du terminal, panne réseau, limite API, crash) laisse une ou
plusieurs lignes `AcquisitionRun` à `running` ou `failed`. La prochaine exécution de la même
commande pour la même spécialité **reprend automatiquement** ces lignes plutôt que de tout
recommencer — voir `tests/test_acquisition_run.py::test_interrupted_run_is_resumed_not_duplicated`.

Une exécution qui s'est terminée avec succès (`completed`) n'est en revanche pas réutilisée : la
campagne suivante (ex. planification hebdomadaire) crée une nouvelle ligne, pour garder un
historique par exécution (`candidates_created`, `duplicates_found`, dates).

## Débit et fournisseur d'embeddings

Chaque candidat créé déclenche **un** appel au fournisseur d'embeddings configuré
(`EMBEDDING_PROVIDER` dans `.env`) pour son résumé (un seul chunk dans la grande majorité des
cas). Avec Voyage AI en compte gratuit (3 requêtes/minute), une campagne de plusieurs dizaines de
candidats peut prendre plusieurs dizaines de minutes — le fournisseur applique lui-même un
retry avec backoff sur 429 (`app/rag/embeddings.py`), aucune action manuelle n'est nécessaire,
mais il faut s'attendre à une exécution lente sur un compte gratuit.

## Tableau de couverture

```bash
python -m app.source_acquisition.coverage --specialty vestibular
```

Affiche, par sujet (VPPB par canal, hypofonction, PPPD, migraine vestibulaire, red flags...) :
nombre de documents `validated`/`indexed`, candidats en attente de revue, documents rétractés
exclus, répartition par type de preuve (guideline/revue systématique/RCT/étude diagnostique),
année de la source la plus récente, et un score de couverture interne (0-100 %, jamais une
évaluation clinique — formule documentée dans `app/source_acquisition/coverage.py`, comparant le
nombre de documents validés à une cible indicative par sujet).

## Aucune indexation automatique

Le CLI ne fait **jamais** passer un document à `validated`. Les candidats créés doivent être
revus et validés manuellement — voir [validation-process.md](validation-process.md) et le README
(section « Valider un candidat »).
