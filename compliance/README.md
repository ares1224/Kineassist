# Dossier de conformité — vue d'ensemble

> Ce dossier documente les choix de conception liés à la confidentialité, la sécurité et les
> limites cliniques de KinéAssist. **Il ne constitue ni un avis juridique, ni une preuve de
> conformité RGPD, ni une certification de dispositif médical.** Voir
> [legal-checklist.md](legal-checklist.md) pour les points explicitement laissés à la vérification
> d'un juriste et d'un spécialiste des dispositifs médicaux avant toute mise en production réelle.

## Finalité prévue

KinéAssist est un assistant conversationnel d'**aide au raisonnement clinique**, réservé aux
masseurs-kinésithérapeutes professionnels authentifiés. Il assiste :

- la formulation d'hypothèses différentielles à partir des éléments décrits par le professionnel ;
- le repérage de drapeaux rouges cliniques ;
- l'identification de questions et d'examens complémentaires pertinents dans le champ de la
  kinésithérapie ;
- la consultation de recommandations et sources documentées et validées par un administrateur
  clinique.

Il **n'est pas** : un outil de diagnostic autonome, un dossier patient, un outil de prescription,
un substitut à l'examen clinique ou à un avis médical/urgentiste. Ces limites sont rappelées dans
le prompt système (`apps/api/app/rag/system_prompt.py`) et dans l'interface (bannière d'accueil,
formulations prudentes imposées).

## Catégories de données traitées

| Catégorie | Description | Table |
|---|---|---|
| Compte professionnel | E-mail, nom affiché, rôle, statut d'approbation | `users` |
| Conversation | Identifiant anonyme, titre choisi par l'utilisateur | `conversations` |
| Message anonymisé | Contenu **après** anonymisation uniquement, métadonnées d'anonymisation (catégories détectées, jamais le texte brut) | `messages` |
| Base de connaissances | Documents et extraits (chunks) provenant de sources publiques/validées, métadonnées bibliographiques | `knowledge_sources`, `knowledge_documents`, `knowledge_chunks` |
| Métriques de récupération | Scores, compteurs, spécialité détectée — jamais de texte | `retrieval_events` |
| Événements de sécurité | Catégorie de drapeau rouge + confiance — jamais de texte | `safety_events` |
| Retour utilisateur | Note (positif/négatif), catégorie, commentaire libre **anonymisé avant stockage** | `feedback` |

**Aucune donnée patient identifiante n'est jamais volontairement conservée.** Le pipeline
d'anonymisation (`apps/api/app/pii/detector.py`) s'exécute avant tout stockage et avant tout envoi
au modèle de langage ; en cas de risque élevé, la donnée n'est ni transmise ni enregistrée (voir
[data-flows.md](data-flows.md)).

## Politique de minimisation

- Aucun champ « identifiant patient » n'existe dans le schéma : seul un identifiant de conversation
  aléatoire existe, sans lien entre conversations.
- Aucune table `patients` ni `medical_records`.
- Les conversations ne sont jamais utilisées pour ré-entraîner un modèle.
- Les événements techniques (`retrieval_events`, `safety_events`) sont volontairement dépourvus de
  texte libre.
- Le commentaire de `feedback` passe par le même anonymiseur que les messages de conversation.

## Durée de conservation et suppression

Voir aussi la page produit `/data-retention` (contenu utilisateur-facing) et
[docs/deployment.md](../docs/deployment.md#purge-automatique).

- Conservation cible des conversations : configurable (`CONVERSATION_RETENTION_DAYS`, 180 jours
  par défaut). **La purge planifiée automatique n'est pas encore implémentée dans le MVP** — voir
  [data-flows.md](data-flows.md) pour le statut détaillé.
- Suppression manuelle immédiate disponible : par conversation (`DELETE /conversations/{id}`) et
  pour le compte entier avec toutes ses conversations (`DELETE /auth/me`), accessible depuis
  l'interface (page « Mon compte »).
- Les documents de la base de connaissances ne sont jamais supprimés silencieusement : un document
  remplacé est archivé (`supersedes_document_id`), l'historique de version reste consultable par un
  administrateur.

## Responsabilités humaines

- **Le kinésithérapeute reste seul décisionnaire clinique.** L'application ne fait qu'assister le
  raisonnement ; elle rappelle systématiquement ses limites (bannière d'accueil, formulations
  prudentes imposées par le prompt système, refus de toute formule affirmative absolue).
- **L'administrateur clinique** valide chaque document avant qu'il ne puisse être utilisé en
  génération (statut `draft` → `validated`), et approuve manuellement chaque nouveau compte
  kinésithérapeute.
- **L'équipe produit/technique** est responsable de la revue et de la validation clinique des
  règles de drapeaux rouges avant toute activation en environnement réel (voir avertissement dans
  `apps/api/app/safety/red_flags.py` et le README).

## Documents associés

- [data-flows.md](data-flows.md) — flux de données détaillés, pipeline d'anonymisation
- [threat-model.md](threat-model.md) — modèle de menace et analyse des risques
- [evaluation-plan.md](evaluation-plan.md) — plan d'évaluation clinique et RAG
- [legal-checklist.md](legal-checklist.md) — points à faire vérifier (RGPD, hébergement de santé,
  qualification dispositif médical, réglementation européenne IA)
