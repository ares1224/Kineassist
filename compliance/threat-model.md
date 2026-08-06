# Modèle de menace et analyse des risques

## Actifs à protéger

1. Identité et données professionnelles des kinésithérapeutes (comptes).
2. Contenu des conversations, même anonymisé (reste un contenu professionnel sensible).
3. Intégrité de la base documentaire (une source falsifiée pourrait induire une décision clinique
   erronée).
4. Disponibilité et fiabilité des garde-fous de sécurité clinique (drapeaux rouges, abstention).

## Acteurs de menace considérés

| Acteur | Motivation | Vecteurs principaux |
|---|---|---|
| Utilisateur externe non authentifié | Accès non autorisé aux conversations | API mal protégée, absence de contrôle d'accès |
| Kinésithérapeute malveillant/compromis | Exfiltration de la base documentaire, abus | Extraction progressive via citations, prompt injection |
| Contenu documentaire piégé | Manipulation du comportement du modèle | Instructions cachées dans un PDF/chunk importé |
| Attaquant réseau | Interception de données en transit | Absence de TLS, cookies non sécurisés |
| Compte administrateur compromis | Validation de fausses sources, accès à tous les comptes | Absence de 2FA, mot de passe faible |

## Risques identifiés et mitigations

| Risque | Mitigation dans le MVP | Statut résiduel |
|---|---|---|
| Fuite de donnée identifiante de patient | Anonymisation avant tout stockage/LLM, blocage si risque élevé | Détection heuristique — faux négatifs possibles sur des formulations non couvertes ; à renforcer par revue humaine continue |
| Accès à la conversation d'un autre utilisateur | Contrôle d'accès serveur systématique (`_get_owned_conversation`), 404 uniforme | — |
| Prompt injection via document importé | Passages encadrés comme données dans le prompt, prompt système interdisant d'exécuter des instructions de passages | Dépend aussi du respect de la consigne par le fournisseur LLM réel choisi — à tester en continu |
| Extraction progressive de la base documentaire | Citations limitées à 5 passages par réponse, extraits bornés à 400 caractères, accès direct aux documents réservé à l'admin | Un utilisateur déterminé pourrait reconstituer un document par de nombreuses requêtes ciblées — à surveiller (rate limiting, alerting) |
| Faux négatif de sécurité (drapeau rouge manqué) | Règles combinant plusieurs signaux, seuil conservateur, catégorie « risque suicidaire » single-keyword à dessein | **Risque clinique critique non résiduel à zéro** — nécessite validation humaine avant production, voir README |
| Faux positif de sécurité (drapeau rouge à tort) | Coût jugé acceptable (interruption + vigilance) face au risque de faux négatif | Peut générer de la lassitude si trop fréquent — à mesurer (voir evaluation-plan.md) |
| Compromission d'un compte kinésithérapeute | JWT courts, cookies httpOnly/secure/SameSite, rate limiting sur login | Pas de 2FA au MVP |
| Compromission d'un compte administrateur | Mêmes mitigations + accès admin distinct du rôle kiné | Pas de journal d'audit détaillé des actions admin au-delà des logs techniques |
| Déni de service applicatif | Rate limiting par IP (slowapi) | En mémoire par instance — nécessite un backend partagé en multi-instance |
| Falsification d'une source documentaire | Statut `draft`/`validated`, validation explicite par un administrateur nommé, checksum enregistré | Pas de signature cryptographique des documents |

## Limites du système (rappel)

Voir README « Limites connues du MVP » et `docs/rag-pipeline.md#pourquoi-ce-nest-pas-une-garantie-zéro-hallucination`.
Le système ne garantit :

- ni l'absence totale de fuite de donnée identifiante (détection heuristique, pas exhaustive) ;
- ni l'absence totale d'hallucination clinique (mitigée, pas éliminée) ;
- ni la détection exhaustive de tous les drapeaux rouges possibles.

Ces limites doivent être communiquées explicitement aux utilisateurs (fait dans l'interface) et
faire l'objet d'une supervision humaine continue.
