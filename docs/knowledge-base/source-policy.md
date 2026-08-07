# Politique de sources

Règles appliquées par l'infrastructure d'acquisition (`app/source_acquisition/`,
`app/services/dedup.py`, `app/services/ingestion.py`). Voir aussi
[evidence-sources.md](../evidence-sources.md) pour la hiérarchie A-E des sources.

## Sources autorisées

- **PubMed / MEDLINE** (`app/sources/pubmed/`) — recherche et métadonnées complètes via NCBI
  E-utilities.
- **Europe PMC** (`app/sources/europe_pmc/`) — recherche, détection de texte intégral en accès
  ouvert, licence.
- **Crossref** (`app/sources/crossref/`) — vérification de DOI, jamais présenté comme la preuve
  clinique elle-même.
- **PEDro / DiTA** — import **contrôlé** uniquement (`POST /admin/sources/import/pedro|dita`,
  saisie manuelle par l'administrateur à partir de la notice consultée). Aucun scraping.
- **Domaines institutionnels/sociétés savantes** — via `TrustedSourceDomain`
  (`/admin/trusted-domains`) : une inscription en liste blanche **ne rend pas** un document
  automatiquement fiable, chaque document reste validé individuellement.

## Sources explicitement exclues

Blogs, forums, Reddit/Quora, Wikipédia comme preuve clinique, réseaux sociaux, vidéos sans
référence, pages commerciales/marketing, contenus fabricants comme preuve d'efficacité, articles
de presse, contenus générés par IA, réponses d'autres chatbots, sites sans auteur/date, revues
prédatrices, articles rétractés, copies illégales, contenus récupérés en contournant un paywall.
Rien dans le pipeline ne télécharge ou n'extrait ce type de contenu.

## Google Scholar

Jamais scrapé, jamais conservé comme source finale. Un usage manuel par l'administrateur comme
outil de *découverte* est possible, mais la citation finale doit toujours pointer vers l'article
réel (DOI/PMID retrouvé via PubMed/Europe PMC/Crossref) — jamais vers une page Google Scholar.

## Dédoublonnage multi-sources (section 18)

Un même article retrouvé via PubMed **et** Europe PMC **et** PEDro doit rester **un seul**
`KnowledgeDocument`. `app/services/dedup.find_existing_document` résout par ordre de fiabilité :

1. DOI normalisé (minuscules, préfixes `https://doi.org/`/`doi:` retirés)
2. PMID
3. PMCID
4. PEDro ID
5. DiTA ID
6. Titre normalisé (minuscules, ponctuation retirée) — en dernier recours uniquement, jamais de
   similarité floue de contenu qui risquerait de fusionner deux études réellement distinctes.

Quand un doublon est détecté lors d'une nouvelle acquisition, aucun second document n'est créé :
une `ExternalReference` supplémentaire est ajoutée au document existant
(`register_external_reference`), idempotente par (source, identifiant).

## Ce que le LLM ne fait jamais dans ce pipeline

- Déclarer une source fiable ou un domaine de confiance.
- Déterminer définitivement le niveau de preuve ou la fiabilité.
- Déclarer un article non rétracté (uniquement dérivé des métadonnées PubMed/Crossref).
- Inventer un DOI, un PMID, une licence.
- Valider cliniquement un document (la validation finale reste humaine, section 21).
- Classer un document par spécialité/sous-spécialité — `app.taxonomy.classify_document` est un
  matching de mots-clés déterministe, sans appel LLM.
