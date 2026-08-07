# Pipeline RAG anti-hallucination

Implémentation : `apps/api/app/rag/pipeline.py` orchestre les modules décrits ci-dessous ; le
point d'entrée HTTP est `POST /conversations/{id}/messages` (`apps/api/app/routers/conversations.py`).

## Étapes (dans l'ordre, non contournable)

1. **Anonymisation** (`app/pii/detector.py`) — le message brut n'est jamais transmis plus loin.
   Risque `high` → blocage total (rien n'est envoyé au modèle ni stocké) ; risque `none/low/medium`
   → remplacement des éléments détectés par des balises (`[NOM_SUPPRIMÉ]`, etc.) et poursuite avec
   le texte nettoyé uniquement.
2. **Détection de spécialité** (`app/rag/specialty.py`) — heuristique par mots-clés, utilisée pour
   filtrer la recherche et journaliser `retrieval_events.specialty_detected`.
3. **Repérage des drapeaux rouges** (`app/safety/red_flags.py`) — règles déterministes combinant
   motifs forts et cooccurrence contextuelle (jamais un simple mot-clé isolé), seuil de confiance
   conservateur (0.6). Si déclenché : le raisonnement clinique standard est **interrompu**, une
   réponse de sécurité prioritaire est produite (`build_safety_response`), la recherche
   documentaire n'est pas exécutée, et un `safety_events` (catégorie + confiance uniquement) est
   journalisé.
4. **Recherche hybride** (`app/rag/retrieval.py`) — en parallèle :
   - lexicale : `pg_trgm` `similarity()` sur `knowledge_chunks.content` ;
   - vectorielle : distance cosinus `pgvector` sur les embeddings ;
   - filtrage par `status = validated` (jamais un document brouillon/archivé) et, si détectée,
     par spécialité.
5. **Fusion** (`app/rag/fusion.py#reciprocal_rank_fusion`) — Reciprocal Rank Fusion des deux
   classements.
6. **Reranking** (`app/rag/fusion.py#MockReranker`, pluggable) — recouvrement lexical pondéré par
   défaut ; remplaçable par un cross-encoder réel en implémentant `Reranker`.
7. **Sélection / abstention** (`app/rag/fusion.py#select_top_passages`) — au plus 5 passages,
   seuil minimal de score ; si aucun passage ne franchit le seuil, **abstention immédiate** (le
   LLM n'est même pas appelé) avec le message type de la section 11 du cahier des charges.
8. **Construction du prompt** (`app/rag/prompt_builder.py`) — sépare strictement historique,
   question courante et passages numérotés, avec un avertissement explicite indiquant que les
   passages sont des **données**, jamais des instructions (défense anti prompt-injection).
9. **Génération** (`app/llm/` — `factory.py` sélectionne le fournisseur actif, `groq_provider.py`
   en production) — le prompt système versionné (`app/prompts/kineassist_groq_v1.txt`, chargé par
   `app/rag/system_prompt.py`, `SYSTEM_PROMPT_VERSION`) interdit explicitement d'utiliser des
   connaissances hors des passages fournis pour toute affirmation clinique : le LLM formule et
   synthétise, il n'est jamais la source de vérité clinique.
10. **Vérification des affirmations** (`app/rag/verification.py#verify_answer`) — découpe la
    réponse en phrases, classe chacune (`soutenue`, `partiellement_soutenue`, `non_soutenue`,
    `non_clinique`) par recouvrement lexical avec les passages sélectionnés, détecte les tournures
    absolues interdites (« il s'agit certainement de… », etc.).
11. **Correction** (`app/rag/pipeline.py#finalize_answer`) — toute phrase `non_soutenue` est
    retirée (`strip_unsupported_claims`) ; si plus rien ne subsiste, le message d'abstention est
    renvoyé. Le niveau de documentation final (`solid`/`partial`/`insufficient`/`contradictory`)
    est recalculé sur le texte définitif.
12. **Citations** — une citation n'est incluse que si son numéro `[n]` apparaît réellement dans le
    texte final (pas de citation orpheline), avec un extrait borné à 400 caractères (limite la
    reconstitution progressive de la base documentaire, section 17).
13. **Persistance** — seul le contenu final (nettoyé, vérifié) est stocké ; le flux brut de tokens
    n'est jamais persisté tel quel.

## Pourquoi ce n'est pas une garantie « zéro hallucination »

Le système ne prétend pas éliminer toute hallucination. Il réduit le risque par :

- récupération contrôlée (uniquement documents `validated`) ;
- citations vérifiables et bornées ;
- vérification post-génération avec suppression des affirmations non soutenues ;
- abstention préférée à la spéculation (voir `ABSTENTION_MESSAGE`) ;
- prompt système non modifiable interdisant l'usage de connaissances générales pour toute
  affirmation clinique ;
- supervision humaine obligatoire (le kinésithérapeute reste décisionnaire, voir la bannière
  d'accueil de l'application).

## Niveaux de documentation affichés

| Valeur interne | Libellé affiché |
|---|---|
| `solid` | Documentation solide |
| `partial` | Documentation partielle |
| `insufficient` | Informations insuffisantes |
| `contradictory` | Sources contradictoires |

Aucun pourcentage de confiance pseudo-scientifique n'est jamais affiché (section 11).

## Limites du MVP (voir aussi README « Limites connues »)

- Le reranker et le vérificateur sont des implémentations déterministes par recouvrement lexical,
  pas des modèles entraînés — documentées comme telles dans le code (`MockReranker`,
  `verify_answer`). Elles sont suffisantes pour exercer tout le pipeline et ses garde-fous, mais
  une mise en production réelle devrait les remplacer par des composants plus robustes
  (cross-encoder, vérification par LLM dédiée) tout en conservant la même interface.
- Le fournisseur d'embeddings mock ne capture aucune sémantique réelle (voir README).
