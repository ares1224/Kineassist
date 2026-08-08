"""Taxonomie vestibulaire (section 11 du cahier des charges « base de
connaissances ») — axe prioritaire n°1 de l'acquisition documentaire.

Chaque terme porte des mots-clés bilingues (français/anglais) utilisés pour :
- construire le catalogue de requêtes PubMed/Europe PMC (`source_acquisition`) ;
- taguer automatiquement un candidat comme `vestibular_priority=true` ;
- alimenter les filtres de l'administration (couverture par pathologie).

Cette liste ne prétend pas être exhaustive de la littérature vestibulaire :
elle couvre les entités explicitement demandées, avec la possibilité de
l'étendre sans toucher au reste du pipeline (voir `app/taxonomy/classify.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.taxonomy.models import TaxonomyCategory, TaxonomyTerm

SUBSPECIALTY = "vestibular"

_PATHOLOGIES = [
    ("vppb_posterior", "VPPB du canal postérieur", "Posterior canal BPPV",
     ("posterior canal bppv", "posterior semicircular canal", "vppb postérieur")),
    ("vppb_horizontal", "VPPB du canal horizontal", "Horizontal canal BPPV",
     ("horizontal canal bppv", "lateral canal bppv", "vppb horizontal", "vppb latéral")),
    ("vppb_anterior", "VPPB du canal antérieur", "Anterior canal BPPV",
     ("anterior canal bppv", "superior canal bppv", "vppb antérieur")),
    ("vppb_general", "Vertige positionnel paroxystique bénin", "Benign paroxysmal positional vertigo",
     ("bppv", "benign paroxysmal positional vertigo", "vertige positionnel paroxystique bénin")),
    ("canalolithiasis", "Canalolithiase", "Canalolithiasis", ("canalolithiasis", "canalithiasis")),
    ("cupulolithiasis", "Cupulolithiase", "Cupulolithiasis", ("cupulolithiasis", "cupulolithiase")),
    ("uvh", "Hypofonction vestibulaire périphérique unilatérale", "Unilateral vestibular hypofunction",
     ("unilateral vestibular hypofunction", "unilateral vestibulopathy", "hypofonction vestibulaire unilatérale")),
    ("bvh", "Hypofonction vestibulaire périphérique bilatérale", "Bilateral vestibular hypofunction",
     ("bilateral vestibular hypofunction", "bilateral vestibulopathy", "hypofonction vestibulaire bilatérale")),
    ("vestibular_neuritis", "Névrite vestibulaire", "Vestibular neuritis",
     ("vestibular neuritis", "acute unilateral vestibulopathy", "névrite vestibulaire")),
    ("labyrinthitis", "Labyrinthite", "Labyrinthitis", ("labyrinthitis", "labyrinthite")),
    ("menieres_disease", "Maladie de Ménière", "Meniere's disease",
     ("meniere", "ménière", "endolymphatic hydrops")),
    ("vestibular_migraine", "Migraine vestibulaire", "Vestibular migraine",
     ("vestibular migraine", "migraine vestibulaire", "migrainous vertigo")),
    ("post_traumatic_vertigo", "Vertige post-traumatique", "Post-traumatic vertigo",
     ("post-traumatic vertigo", "post traumatic dizziness", "vertige post-traumatique")),
    ("post_concussion_vestibular", "Troubles vestibulaires post-commotionnels", "Post-concussion vestibular disorders",
     ("post-concussion vestibular", "concussion dizziness", "commotion cérébrale vertige", "syndrome post-commotionnel")),
    ("cervicogenic_dizziness", "Vertiges cervicogéniques", "Cervicogenic dizziness",
     ("cervicogenic dizziness", "cervical vertigo", "vertige cervicogénique")),
    ("presbyvestibulopathy", "Presbyvestibulie", "Presbyvestibulopathy",
     ("presbyvestibulopathy", "presbyvestibulie", "age-related vestibular")),
    ("vestibular_paroxysmia", "Paroxysmie vestibulaire", "Vestibular paroxysmia",
     ("vestibular paroxysmia", "paroxysmie vestibulaire")),
    ("sscd", "Déhiscence du canal semi-circulaire supérieur", "Superior canal dehiscence",
     ("superior canal dehiscence", "sscd", "déhiscence canal semi-circulaire")),
    ("perilymphatic_fistula", "Fistule périlymphatique", "Perilymphatic fistula",
     ("perilymphatic fistula", "fistule périlymphatique")),
    ("vestibular_schwannoma", "Schwannome vestibulaire", "Vestibular schwannoma",
     ("vestibular schwannoma", "acoustic neuroma", "schwannome vestibulaire")),
    ("ototoxicity", "Ototoxicité", "Ototoxicity", ("ototoxicity", "ototoxic", "ototoxicité")),
    ("pediatric_vestibular", "Troubles vestibulaires pédiatriques", "Pediatric vestibular disorders",
     ("pediatric vestibular", "paediatric vestibular", "vestibulaire pédiatrique")),
    ("geriatric_vestibular", "Troubles vestibulaires gériatriques", "Geriatric vestibular disorders",
     ("geriatric vestibular", "older adults dizziness", "vestibulaire gériatrique")),
    ("motion_sickness", "Mal des transports", "Motion sickness",
     ("motion sickness", "mal des transports", "car sickness")),
    ("visual_dependence", "Dépendance visuelle", "Visual dependence",
     ("visual dependence", "visual vertigo", "dépendance visuelle")),
    ("persistent_dizziness", "Dizziness persistant", "Persistent dizziness",
     ("persistent dizziness", "chronic dizziness", "dizziness persistant")),
    ("pppd", "Vertige postural-perceptif persistant (PPPD)", "Persistent postural-perceptual dizziness",
     ("pppd", "persistent postural-perceptual dizziness", "vertige postural-perceptif persistant")),
    ("central_vestibular", "Atteintes vestibulaires centrales", "Central vestibular disorders",
     ("central vestibular disorder", "central vertigo", "atteinte vestibulaire centrale")),
    ("cerebellar_disorders", "Troubles cérébelleux", "Cerebellar disorders",
     ("cerebellar disorder", "cerebellar ataxia", "trouble cérébelleux")),
    ("posterior_circulation_stroke", "AVC de la circulation postérieure", "Posterior circulation stroke",
     ("posterior circulation stroke", "vertebrobasilar stroke", "avc circulation postérieure"), True),
    ("ms_vestibular", "Sclérose en plaques avec symptômes vestibulaires", "Multiple sclerosis vestibular symptoms",
     ("multiple sclerosis vestibular", "sclérose en plaques vestibulaire")),
    ("parkinson_balance", "Maladie de Parkinson et équilibre", "Parkinson's disease and balance",
     ("parkinson balance", "parkinson postural instability", "parkinson équilibre")),
    ("ataxia", "Ataxies", "Ataxias", ("ataxia", "ataxie")),
    ("oculomotor_disorders", "Troubles oculomoteurs", "Oculomotor disorders",
     ("oculomotor disorder", "eye movement disorder", "trouble oculomoteur")),
    ("oscillopsia", "Oscillopsie", "Oscillopsia", ("oscillopsia", "oscillopsie")),
    ("multifactorial_balance", "Troubles de l'équilibre d'origine multifactorielle", "Multifactorial dizziness/imbalance",
     ("multifactorial dizziness", "multifactorial imbalance", "déséquilibre multifactoriel")),
    ("acute_vestibular_syndrome", "Syndrome vestibulaire aigu", "Acute vestibular syndrome",
     ("acute vestibular syndrome", "syndrome vestibulaire aigu"), True),
]

_ANATOMY = [
    ("semicircular_canals", "Canaux semi-circulaires", "Semicircular canals", ("semicircular canal", "canal semi-circulaire")),
    ("utricle", "Utricule", "Utricle", ("utricle", "utricule")),
    ("saccule", "Saccule", "Saccule", ("saccule",)),
    ("otolith_organs", "Organes otolithiques", "Otolith organs", ("otolith organ", "organe otolithique")),
    ("hair_cells", "Cellules ciliées", "Hair cells", ("hair cell", "cellule ciliée")),
    ("vestibular_nerve", "Nerf vestibulaire", "Vestibular nerve", ("vestibular nerve", "nerf vestibulaire")),
    ("vestibular_nuclei", "Noyaux vestibulaires", "Vestibular nuclei", ("vestibular nuclei", "noyau vestibulaire")),
    ("cerebellum_vestibular", "Cervelet (voies vestibulaires)", "Cerebellum (vestibular pathways)", ("cerebellum vestibular",)),
    ("vestibulospinal_tract", "Voies vestibulo-spinales", "Vestibulospinal tract",
     ("vestibulospinal", "voie vestibulo-spinale")),
    ("vor_pathway", "Voies vestibulo-oculaires", "Vestibulo-ocular pathways",
     ("vestibulo-ocular pathway", "voie vestibulo-oculaire")),
    ("vor", "Réflexe vestibulo-oculaire", "Vestibulo-ocular reflex",
     ("vestibulo-ocular reflex", "vor gain", "réflexe vestibulo-oculaire")),
    ("vestibular_compensation", "Compensation vestibulaire", "Vestibular compensation",
     ("vestibular compensation", "compensation vestibulaire")),
    ("vestibular_adaptation", "Adaptation vestibulaire", "Vestibular adaptation",
     ("vestibular adaptation", "adaptation vestibulaire")),
    ("vestibular_substitution", "Substitution vestibulaire", "Vestibular substitution",
     ("vestibular substitution", "substitution vestibulaire")),
    ("vestibular_habituation", "Habituation vestibulaire", "Vestibular habituation",
     ("vestibular habituation", "habituation vestibulaire")),
]

_ASSESSMENTS = [
    ("dix_hallpike", "Test de Dix-Hallpike", "Dix-Hallpike test", ("dix-hallpike", "dix hallpike")),
    ("supine_roll_test", "Supine roll test", "Supine roll test", ("supine roll test", "roll test")),
    ("hit", "Head impulse test", "Head impulse test", ("head impulse test", "hit vestibular")),
    ("vhit", "Video head impulse test", "Video head impulse test", ("video head impulse", "vhit")),
    ("dynamic_visual_acuity", "Acuité visuelle dynamique", "Dynamic visual acuity",
     ("dynamic visual acuity", "acuité visuelle dynamique")),
    ("head_shaking_test", "Head-shaking test", "Head-shaking nystagmus test", ("head-shaking test", "head shaking nystagmus")),
    ("skew_deviation", "Skew deviation", "Skew deviation", ("skew deviation",)),
    ("spontaneous_nystagmus", "Nystagmus spontané", "Spontaneous nystagmus", ("spontaneous nystagmus", "nystagmus spontané")),
    ("gaze_evoked_nystagmus", "Nystagmus provoqué par le regard", "Gaze-evoked nystagmus",
     ("gaze-evoked nystagmus", "gaze evoked nystagmus")),
    ("smooth_pursuit", "Poursuite oculaire", "Smooth pursuit", ("smooth pursuit", "poursuite oculaire")),
    ("saccades_test", "Saccades", "Saccades", ("saccade test", "saccadic eye movement")),
    ("vor_suppression", "Suppression du réflexe vestibulo-oculaire", "VOR suppression",
     ("vor suppression", "suppression réflexe vestibulo-oculaire")),
    ("tandem_gait", "Marche en tandem", "Tandem gait", ("tandem gait", "marche en tandem")),
    ("fukuda_test", "Test de Fukuda", "Fukuda stepping test", ("fukuda test", "fukuda stepping")),
    ("romberg_test", "Test de Romberg", "Romberg test", ("romberg test",)),
    ("mctsib", "mCTSIB", "Modified CTSIB", ("mctsib", "clinical test of sensory interaction")),
    ("functional_gait_assessment", "Functional Gait Assessment", "Functional Gait Assessment",
     ("functional gait assessment", "fga scale")),
    ("dynamic_gait_index", "Dynamic Gait Index", "Dynamic Gait Index", ("dynamic gait index", "dgi scale")),
    ("timed_up_and_go", "Timed Up and Go", "Timed Up and Go", ("timed up and go", "tug test")),
    ("mini_bestest", "Mini-BESTest", "Mini-BESTest", ("mini-bestest", "mini bestest")),
    ("berg_balance_scale", "Berg Balance Scale", "Berg Balance Scale", ("berg balance scale",)),
    ("dhi", "Dizziness Handicap Inventory", "Dizziness Handicap Inventory", ("dizziness handicap inventory", "dhi score")),
    ("abc_scale", "Activities-specific Balance Confidence Scale", "Activities-specific Balance Confidence Scale",
     ("activities-specific balance confidence", "abc scale")),
    ("visual_vertigo_scale", "Visual Vertigo Analogue Scale", "Visual Vertigo Analogue Scale",
     ("visual vertigo analogue scale",)),
    ("motion_sensitivity_quotient", "Motion Sensitivity Quotient", "Motion Sensitivity Quotient",
     ("motion sensitivity quotient",)),
    ("cvemp", "VEMP cervical", "Cervical VEMP", ("cervical vemp", "cvemp", "vemp cervical")),
    ("ovemp", "VEMP oculaire", "Ocular VEMP", ("ocular vemp", "ovemp", "vemp oculaire")),
    ("vng", "Vidéonystagmographie", "Videonystagmography", ("videonystagmography", "vng test", "vidéonystagmographie")),
    ("eng", "Électronystagmographie", "Electronystagmography", ("electronystagmography", "eng test", "électronystagmographie")),
    ("caloric_test", "Épreuve calorique", "Caloric test", ("caloric test", "épreuve calorique")),
    ("rotary_chair", "Fauteuil rotatoire", "Rotary chair test", ("rotary chair", "rotational chair", "fauteuil rotatoire")),
    ("dynamic_posturography", "Posturographie dynamique", "Dynamic posturography",
     ("dynamic posturography", "computerized dynamic posturography", "posturographie dynamique")),
]

_HINTS = [
    ("hints_exam", "HINTS (Head Impulse, Nystagmus, Test of Skew)", "HINTS exam",
     ("hints exam", "head impulse nystagmus test of skew", "hints battery")),
]

_MANEUVERS = [
    ("epley_maneuver", "Manœuvre d'Epley", "Epley maneuver", ("epley maneuver", "manœuvre d'epley")),
    ("semont_maneuver", "Manœuvre de Semont", "Semont maneuver", ("semont maneuver", "manœuvre de semont")),
    ("barbecue_roll", "Barbecue roll", "Barbecue roll maneuver", ("barbecue roll", "log roll maneuver")),
    ("lempert_maneuver", "Manœuvre de Lempert", "Lempert maneuver", ("lempert maneuver",)),
    ("gufoni_maneuver", "Manœuvre de Gufoni", "Gufoni maneuver", ("gufoni maneuver",)),
    ("appiani_maneuver", "Manœuvre d'Appiani", "Appiani maneuver", ("appiani maneuver",)),
    ("zuma_maneuver", "Manœuvre de Zuma", "Zuma maneuver", ("zuma maneuver", "zuma y terré")),
    ("anterior_canal_maneuver", "Manœuvres du canal antérieur", "Anterior canal repositioning maneuvers",
     ("anterior canal maneuver", "manœuvre canal antérieur")),
    ("brandt_daroff", "Exercices de Brandt-Daroff", "Brandt-Daroff exercises", ("brandt-daroff", "brandt daroff")),
    ("canalith_repositioning", "Manœuvre de repositionnement des canalithes", "Canalith repositioning procedure",
     ("canalith repositioning", "repositioning maneuver", "manœuvre de repositionnement")),
]

_REHAB = [
    ("gaze_stabilization", "Exercices de stabilisation du regard", "Gaze stabilization exercises",
     ("gaze stabilization", "stabilisation du regard")),
    ("vor_x1", "Exercices VOR x1", "VOR x1 exercises", ("vor x1", "vor times 1")),
    ("vor_x2", "Exercices VOR x2", "VOR x2 exercises", ("vor x2", "vor times 2")),
    ("optokinetic_rehab", "Rééducation optocinétique", "Optokinetic stimulation rehabilitation",
     ("optokinetic stimulation", "rééducation optocinétique")),
    ("vr_rehab", "Réalité virtuelle en rééducation vestibulaire", "Virtual reality vestibular rehabilitation",
     ("virtual reality vestibular", "réalité virtuelle vestibulaire")),
    ("fall_prevention_vestibular", "Prévention des chutes (vestibulaire)", "Falls prevention (vestibular)",
     ("falls prevention vestibular", "prévention des chutes vestibulaire")),
    ("vestibular_rehab_general", "Rééducation vestibulaire", "Vestibular rehabilitation",
     ("vestibular rehabilitation", "vestibular rehabilitation therapy", "vrt", "rééducation vestibulaire")),
    ("dual_task_training", "Entraînement en double tâche", "Dual-task training",
     ("dual-task training", "dual task balance", "double tâche")),
    ("home_exercise_program_vestibular", "Programme d'exercices à domicile (vestibulaire)", "Home exercise program (vestibular)",
     ("home exercise program vestibular", "programme domicile vestibulaire")),
]

VESTIBULAR_TERMS: list[TaxonomyTerm] = [
    *[
        TaxonomyTerm(id_, fr, en, TaxonomyCategory.PATHOLOGY, SUBSPECIALTY, kw, is_red_flag)
        for (id_, fr, en, kw, *rest) in _PATHOLOGIES
        for is_red_flag in [bool(rest and rest[0])]
    ],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.ANATOMY_PHYSIOLOGY, SUBSPECIALTY, kw) for id_, fr, en, kw in _ANATOMY],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.ASSESSMENT, SUBSPECIALTY, kw) for id_, fr, en, kw in _ASSESSMENTS],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.ASSESSMENT, SUBSPECIALTY, kw, True) for id_, fr, en, kw in _HINTS],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.MANEUVER, SUBSPECIALTY, kw) for id_, fr, en, kw in _MANEUVERS],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.INTERVENTION, SUBSPECIALTY, kw) for id_, fr, en, kw in _REHAB],
]

# Pathologies utilisées pour le tableau de couverture (section 30) —
# regroupement volontairement plus large que la liste complète ci-dessus.
COVERAGE_TOPICS: tuple[str, ...] = (
    "vppb_posterior", "vppb_horizontal", "vppb_anterior", "uvh", "bvh", "vestibular_neuritis",
    "acute_vestibular_syndrome", "vestibular_migraine", "pppd", "menieres_disease",
    "presbyvestibulopathy", "post_concussion_vestibular", "central_vestibular",
    "vestibular_rehab_general",
)

# --- Métadonnées vestibulaires dérivées (section 21) ---
#
# Dérivées UNIQUEMENT des identifiants de termes taxonomiques déjà trouvés
# par correspondance de mots-clés (`classify_document`) : jamais du LLM,
# jamais inventées. Un champ reste `None` plutôt que d'être deviné
# (section 21/38 : "ne jamais inventer une valeur").

_CENTRAL_TERM_IDS = frozenset({
    "central_vestibular", "cerebellar_disorders", "posterior_circulation_stroke",
    "ms_vestibular", "parkinson_balance", "ataxia", "oculomotor_disorders",
})

_PERIPHERAL_TERM_IDS = frozenset({
    "vppb_posterior", "vppb_horizontal", "vppb_anterior", "vppb_general",
    "canalolithiasis", "cupulolithiasis", "uvh", "bvh", "vestibular_neuritis",
    "labyrinthitis", "menieres_disease", "sscd", "perilymphatic_fistula",
    "vestibular_schwannoma", "ototoxicity", "presbyvestibulopathy",
})

_CANAL_BY_TERM_ID = {
    "vppb_posterior": "posterior",
    "vppb_horizontal": "horizontal",
    "vppb_anterior": "anterior",
}

_BPPV_MECHANISM_BY_TERM_ID = {
    "canalolithiasis": "canalolithiasis",
    "cupulolithiasis": "cupulolithiasis",
}


@dataclass(frozen=True)
class VestibularMetadata:
    """Champs de classification fine (`section 21`) — tous optionnels,
    jamais renseignés par supposition. Utilisée uniquement quand
    `ClassificationResult.specialty == "vestibular"` (voir
    `app.services.ingestion`)."""

    vestibular_category: str | None = None
    peripheral_or_central: str | None = None
    affected_canal: str | None = None
    bppv_mechanism: str | None = None
    red_flag_category: str | None = None


def derive_vestibular_metadata(
    matched_term_ids: tuple[str, ...], matched_red_flags: tuple[str, ...]
) -> VestibularMetadata:
    matched = set(matched_term_ids)

    vestibular_category: str | None = None
    for term in VESTIBULAR_TERMS:
        if term.id in matched:
            vestibular_category = term.category.value
            break

    # Quatre issues possibles (jamais seulement "central"/"peripheral") :
    # un document qui mentionne à la fois des termes centraux et
    # périphériques (ex. un article de diagnostic différentiel "névrite
    # vestibulaire vs AVC de la fosse postérieure" — exactement le type de
    # source le plus utile pour le raisonnement sur le syndrome vestibulaire
    # aigu) ne doit JAMAIS être classé "central" par défaut : ce serait
    # exactement le biais qui pousse le système à conclure trop vite à une
    # cause centrale. "uncertain" (`None`) reste réservé aux documents ne
    # mentionnant aucun des deux — jamais deviné.
    has_central = bool(matched & _CENTRAL_TERM_IDS)
    has_peripheral = bool(matched & _PERIPHERAL_TERM_IDS)
    if has_central and has_peripheral:
        peripheral_or_central = "mixed"
    elif has_central:
        peripheral_or_central = "central"
    elif has_peripheral:
        peripheral_or_central = "peripheral"
    else:
        peripheral_or_central = None  # "uncertain" : non déterminable depuis les termes trouvés

    affected_canal = next(
        (canal for term_id, canal in _CANAL_BY_TERM_ID.items() if term_id in matched), None
    )
    bppv_mechanism = next(
        (mech for term_id, mech in _BPPV_MECHANISM_BY_TERM_ID.items() if term_id in matched), None
    )
    red_flag_category = matched_red_flags[0] if matched_red_flags else None

    return VestibularMetadata(
        vestibular_category=vestibular_category,
        peripheral_or_central=peripheral_or_central,
        affected_canal=affected_canal,
        bppv_mechanism=bppv_mechanism,
        red_flag_category=red_flag_category,
    )
