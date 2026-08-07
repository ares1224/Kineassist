# Taxonomie vestibulaire

Source : [`app/taxonomy/vestibular.py`](../../apps/api/app/taxonomy/vestibular.py). Axe
prioritaire n°1 de la campagne d'acquisition (50 % de la répartition initiale, section 2).

Chaque terme porte des mots-clés bilingues français/anglais utilisés par
`app.taxonomy.classify.classify_document` pour :

- taguer un candidat `vestibular_priority=true` ;
- renseigner `subspecialty` (ex. `vppb_posterior`, `uvh`, `pppd`...) ;
- alimenter le catalogue de requêtes ([query-catalog.md](query-catalog.md)).

## Catégories couvertes

| Catégorie | Exemples de termes |
|---|---|
| Pathologies/syndromes | VPPB (canal postérieur/horizontal/antérieur, canalolithiase, cupulolithiase), hypofonction uni/bilatérale, névrite vestibulaire, labyrinthite, maladie de Ménière, migraine vestibulaire, vertige post-traumatique, troubles post-commotionnels, vertiges cervicogéniques, presbyvestibulie, paroxysmie vestibulaire, déhiscence du canal semi-circulaire supérieur, fistule périlymphatique, schwannome vestibulaire, ototoxicité, PPPD, atteintes centrales/cérébelleuses, AVC de la circulation postérieure, sclérose en plaques, Parkinson, ataxies, oscillopsie, syndrome vestibulaire aigu... |
| Anatomie/physiologie | Canaux semi-circulaires, utricule, saccule, cellules ciliées, nerf/noyaux vestibulaires, voies vestibulo-spinales/oculaires, réflexe vestibulo-oculaire, compensation/adaptation/substitution/habituation |
| Tests/évaluations | Dix-Hallpike, supine roll test, head impulse test (+ vidéo), acuité visuelle dynamique, head-shaking test, skew deviation, nystagmus, poursuite/saccades, Fukuda, Romberg, mCTSIB, Functional Gait Assessment, Dynamic Gait Index, Timed Up and Go, Mini-BESTest, Berg Balance Scale, DHI, ABC Scale, VEMP cervical/oculaire, VNG/ENG, épreuve calorique, fauteuil rotatoire, posturographie dynamique |
| HINTS | Head Impulse, Nystagmus, Test of Skew — voir avertissement sécurité clinique ci-dessous |
| Manœuvres | Epley, Semont, barbecue roll, Lempert, Gufoni, Appiani, Zuma, Brandt-Daroff, manœuvres du canal antérieur |
| Rééducation | Stabilisation du regard, VOR x1/x2, habituation optocinétique, réalité virtuelle, double tâche, programme à domicile |

## Distinctions à ne jamais fusionner (tests, section 33)

- VPPB du canal postérieur ≠ horizontal ≠ antérieur (manœuvres différentes selon le canal).
- Canalolithiase ≠ cupulolithiase.
- Hypofonction vestibulaire ≠ VPPB (mécanismes et prise en charge distincts).
- Vestibulaire périphérique ≠ atteinte centrale (enjeu de sécurité, voir ci-dessous).
- Vertige épisodique ≠ syndrome vestibulaire aigu continu.
- Migraine vestibulaire ≠ VPPB.
- PPPD ≠ hypofonction.
- Test diagnostique (ex. Dix-Hallpike) ≠ intervention thérapeutique (ex. manœuvre d'Epley).

Testé dans `tests/test_taxonomy.py::test_vppb_posterior_and_horizontal_are_distinct_terms`.

## Sécurité clinique : HINTS et syndrome vestibulaire aigu

`acute_vestibular_syndrome` et `posterior_circulation_stroke` sont marqués `is_red_flag=True`
dans la taxonomie. Le HINTS n'est jamais présenté comme un test grand public : son utilisation et
son interprétation dépendent du tableau clinique, de la présence d'un syndrome vestibulaire aigu
continu, de la formation du professionnel et du contexte médical — cette nuance doit rester dans
tout contenu indexé sur le sujet, jamais simplifiée par la classification automatique (qui ne
fait que *repérer* le sujet, jamais évaluer sa fiabilité clinique).

## Étendre la taxonomie

Ajouter une entrée `TaxonomyTerm` dans la liste appropriée de `vestibular.py` (id, libellés
FR/EN, catégorie, mots-clés). Aucune autre modification n'est nécessaire : la classification, le
tableau de couverture et le catalogue de requêtes s'appuient tous sur cette même source.
