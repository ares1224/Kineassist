# Droits et licences

## Politique générale

- Aucun paywall n'est jamais contourné.
- Aucun texte intégral n'est téléchargé ou reproduit sans vérification de licence.
- Seuls les résumés (abstracts) PubMed/Europe PMC sont indexés par l'acquisition automatisée —
  jamais le texte intégral, même lorsqu'un accès en ligne existe (`full_text_available=False`,
  `open_access` reflète uniquement ce que la source déclare, pas un droit de réutilisation).
- Quand un texte intégral n'est pas légalement accessible : les métadonnées, le DOI, le PMID, le
  lien officiel et le résumé (si son usage est autorisé) sont conservés ; le contenu manquant
  n'est jamais halluciné.

## Champs concernés (`KnowledgeDocument`)

- `full_text_available` (bool) — toujours `False` pour les imports PubMed/Europe PMC/PEDro/DiTA
  actuels de ce dépôt.
- `open_access` (bool) — reflète `isOpenAccess` renvoyé par Europe PMC ; n'implique **pas** une
  licence de réutilisation permissive.
- `licence` (str) — licence déclarée par la source (ex. `cc by`) quand disponible (Europe PMC).
- `copyright_status` — champ disponible, non renseigné automatiquement à ce stade (aucune source
  connectée ne le fournit de façon fiable).
- `license_note` — note libre, toujours renseignée à l'import pour expliciter ce qui a été
  récupéré (« résumé seul, texte intégral non récupéré »).

## Ne jamais prétendre avoir analysé le texte intégral

`license_note` et `extraction_warning` documentent explicitement, sur chaque document importé
automatiquement, que seul le résumé a été indexé — cette information est visible dans
l'administration et empêche de présenter par erreur une analyse comme portant sur le texte
intégral d'un article.
