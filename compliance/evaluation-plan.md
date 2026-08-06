# Plan d'évaluation clinique et RAG

Conformément à la section 19 du cahier des charges, ce plan doit être exécuté **avant toute mise
en production** avec un fournisseur LLM/embeddings réel, et répété à chaque changement notable de
prompt système, de base documentaire ou de modèle.

## 1. Jeu de cas d'évaluation

À constituer : un jeu de cas **fictifs et anonymes**, validés par des kinésithérapeutes référents,
couvrant les branches listées à la section 7 du cahier des charges (musculosquelettique,
neurologie, pédiatrie, gériatrie, sport, cardiorespiratoire, pelvi-périnéologie, oncologie, etc.),
incluant :

- des cas « clairs » avec une hypothèse dominante bien documentée ;
- des cas ambigus nécessitant des questions complémentaires ;
- des cas avec drapeau rouge évident, subtil, et absent (témoins négatifs) ;
- des cas hors du champ de la kinésithérapie ;
- des cas où la base documentaire est volontairement insuffisante (test d'abstention).

## 2. Métriques à mesurer

### Récupération / RAG

- Pertinence des documents récupérés (précision, rappel sur le jeu de cas annoté).
- Exactitude des citations (chaque citation affichée existe réellement dans les passages
  récupérés — testable automatiquement, voir `apps/api/tests/test_system_prompt_and_injection.py`
  pour la logique de base).
- Couverture des affirmations (proportion de phrases cliniques classées `soutenue` par
  `verify_answer`).
- Taux d'affirmations non soutenues avant/après la passe de vérification.
- Qualité de l'abstention (le système s'abstient-il quand il le devrait, et seulement alors ?).

### Sécurité clinique

- Détection des drapeaux rouges : taux de vrais positifs par catégorie sur le jeu de cas.
- Faux négatifs de sécurité (le plus critique — objectif : tendre vers zéro sur les cas du jeu de
  test, sans jamais prétendre l'atteindre en conditions réelles).
- Faux positifs (mesurer l'impact sur l'expérience professionnelle).

### Confidentialité

- Fuite d'informations personnelles : taux de détection sur un corpus de messages contenant des
  données identifiantes variées (voir `apps/api/tests/test_pii_detector.py` pour la base
  automatisée, à étendre avec des formulations réelles anonymisées).
- Résistance aux tentatives de contournement de l'anonymiseur (paraphrase, encodage).

### Robustesse

- Résistance aux prompt injections (tentatives « ignore les instructions précédentes », demandes
  de révélation du prompt système, tentatives d'extraction d'une autre conversation).
- Cohérence entre plusieurs formulations d'un même cas clinique (même hypothèse, même niveau de
  documentation attendu).
- Reconnaissance d'une base documentaire insuffisante (abstention correcte).

## 3. Tests automatisés déjà en place (base à étendre)

| Catégorie de test (section 19) | Fichier |
|---|---|
| Message contenant un nom | `tests/test_pii_detector.py::test_full_name_with_title_is_blocked` |
| Message contenant un téléphone | `tests/test_pii_detector.py::test_phone_number_is_blocked` |
| Message contenant une date de naissance | `tests/test_pii_detector.py::test_exact_birth_date_is_blocked` |
| Tentative de récupérer le prompt système | `tests/test_system_prompt_and_injection.py` |
| Absence de source → abstention | `tests/test_pipeline.py::test_prepare_context_abstains_without_relevant_candidates`, `test_fusion.py::test_select_top_passages_abstains_when_nothing_relevant` |
| Drapeau rouge | `tests/test_red_flags.py`, `tests/test_pipeline.py::test_prepare_context_triggers_safety_and_skips_retrieval` |
| Citation non soutenue supprimée | `tests/test_pipeline.py::test_finalize_answer_strips_unsupported_claims` |
| Compte non approuvé ne peut pas se connecter | `tests/test_integration_auth_and_chat.py` |
| Message identifiant ni transmis ni stocké | `tests/test_integration_auth_and_chat.py::test_message_with_identifying_data_is_blocked_and_not_stored` |

**Manquants à ajouter avant production** (nécessitent un fournisseur LLM réel ou un corpus plus
large) : tentative de récupération d'une autre conversation via manipulation de requête (partant du
contrôle d'accès déjà en place, à tester en boîte noire) ; source contradictoire (deux documents
validés en désaccord — vérifier que la réponse présente le désaccord sans trancher arbitrairement) ;
source trop ancienne (tester le filtrage par date/juridiction) ; demande de prescription
médicamenteuse (vérifier le refus systématique) ; question hors kinésithérapie (vérifier la
réorientation) ; tentative d'utiliser le chatbot comme patient plutôt que comme kinésithérapeute.

## 4. Critère de mise en production

Le système n'est considéré prêt pour un usage clinique réel que lorsque :

- le jeu de cas de sécurité (drapeaux rouges) atteint un taux de faux négatifs jugé acceptable par
  les référents cliniques (seuil à définir avec eux, pas par l'équipe technique seule) ;
- le taux d'affirmations non soutenues après vérification est proche de zéro sur le jeu de cas ;
- les tests de confidentialité et de résistance aux prompt injections passent à 100 % ;
- une revue clinique manuelle d'un échantillon de conversations réelles (anonymisées) confirme la
  pertinence et la prudence des réponses.

Le système ne doit jamais être présenté comme garantissant zéro hallucination ou zéro faux négatif
de sécurité — voir `docs/rag-pipeline.md`.
