"""Taxonomie neurologique (section 13) — axe prioritaire n°2 de l'acquisition
documentaire, après le vestibulaire. Voir `app/taxonomy/vestibular.py` pour
le format des entrées.
"""

from __future__ import annotations

from app.taxonomy.models import TaxonomyCategory, TaxonomyTerm

SUBSPECIALTY = "neurology"

_PATHOLOGIES = [
    ("stroke", "Accident vasculaire cérébral", "Stroke", ("stroke", "cerebrovascular accident", "avc")),
    ("traumatic_brain_injury", "Traumatisme crânien", "Traumatic brain injury",
     ("traumatic brain injury", "tbi", "traumatisme crânien")),
    ("spinal_cord_injury", "Lésion médullaire", "Spinal cord injury", ("spinal cord injury", "lésion médullaire")),
    ("multiple_sclerosis", "Sclérose en plaques", "Multiple sclerosis", ("multiple sclerosis", "sclérose en plaques")),
    ("parkinsons_disease", "Maladie de Parkinson", "Parkinson's disease", ("parkinson's disease", "parkinson disease", "maladie de parkinson")),
    ("cerebral_palsy", "Paralysie cérébrale", "Cerebral palsy", ("cerebral palsy", "paralysie cérébrale")),
    ("peripheral_neuropathy", "Neuropathies périphériques", "Peripheral neuropathy",
     ("peripheral neuropathy", "neuropathie périphérique")),
    ("guillain_barre", "Syndrome de Guillain-Barré", "Guillain-Barré syndrome",
     ("guillain-barré syndrome", "guillain barre syndrome")),
    ("acquired_brain_injury", "Lésions cérébrales acquises", "Acquired brain injury",
     ("acquired brain injury", "lésion cérébrale acquise")),
    ("ataxia_neuro", "Ataxies", "Ataxias", ("ataxia", "ataxie")),
    ("cerebellar_disorders_neuro", "Troubles cérébelleux", "Cerebellar disorders",
     ("cerebellar disorder", "trouble cérébelleux")),
    ("spasticity", "Spasticité", "Spasticity", ("spasticity", "spasticité")),
    ("dystonia", "Dystonie", "Dystonia", ("dystonia", "dystonie")),
    ("tone_disorders", "Troubles du tonus", "Tone disorders", ("tone disorder", "muscle tone disorder", "trouble du tonus")),
    ("neuro_weakness", "Faiblesse musculaire d'origine neurologique", "Neurological muscle weakness",
     ("neurological weakness", "faiblesse neurologique")),
    ("sensory_disorders", "Troubles sensitifs", "Sensory disorders", ("sensory disorder", "trouble sensitif")),
    ("hemineglect", "Héminégligence", "Hemispatial neglect", ("hemispatial neglect", "unilateral neglect", "héminégligence")),
    ("apraxia", "Apraxie", "Apraxia", ("apraxia", "apraxie")),
    ("coordination_disorders", "Troubles de la coordination", "Coordination disorders",
     ("coordination disorder", "trouble de la coordination")),
    ("gait_disorders_neuro", "Troubles de la marche", "Gait disorders", ("gait disorder", "trouble de la marche")),
    ("balance_disorders_neuro", "Troubles de l'équilibre", "Balance disorders",
     ("balance disorder", "postural instability", "trouble de l'équilibre")),
    ("neurological_fatigue", "Fatigue neurologique", "Neurological fatigue",
     ("neurological fatigue", "fatigue neurologique")),
    ("neuropathic_pain", "Douleur neuropathique", "Neuropathic pain", ("neuropathic pain", "douleur neuropathique")),
    ("pediatric_neuro_rehab", "Réadaptation pédiatrique neurologique", "Pediatric neurological rehabilitation",
     ("pediatric neurorehabilitation", "réadaptation pédiatrique neurologique")),
]

_CONCEPTS = [
    ("neuroplasticity", "Neuroplasticité", "Neuroplasticity", ("neuroplasticity", "neuroplasticité")),
    ("motor_learning", "Apprentissage moteur", "Motor learning", ("motor learning", "apprentissage moteur")),
    ("motor_control", "Contrôle moteur", "Motor control", ("motor control", "contrôle moteur")),
    ("task_oriented_practice", "Pratique orientée tâche", "Task-oriented practice",
     ("task-oriented training", "task-specific training", "pratique orientée tâche")),
    ("constraint_induced_therapy", "Thérapie par contrainte induite", "Constraint-induced movement therapy",
     ("constraint-induced movement therapy", "cimt", "thérapie par contrainte induite")),
    ("locomotor_training", "Entraînement locomoteur", "Locomotor training",
     ("locomotor training", "gait training", "entraînement locomoteur")),
    ("robotic_rehab", "Rééducation robotisée", "Robotic rehabilitation",
     ("robotic rehabilitation", "robot-assisted rehabilitation", "rééducation robotisée")),
    ("vr_neuro_rehab", "Réalité virtuelle en neuro-rééducation", "Virtual reality neurorehabilitation",
     ("virtual reality rehabilitation", "réalité virtuelle rééducation")),
    ("fes", "Stimulation électrique fonctionnelle", "Functional electrical stimulation",
     ("functional electrical stimulation", "fes therapy", "stimulation électrique fonctionnelle")),
    ("fall_prevention_neuro", "Prévention des chutes (neurologie)", "Falls prevention (neurology)",
     ("falls prevention neurological", "prévention des chutes neurologie")),
    ("assistive_devices", "Aides techniques", "Assistive devices", ("assistive device", "aide technique")),
    ("wheelchair", "Fauteuil roulant", "Wheelchair", ("wheelchair", "fauteuil roulant")),
    ("transfer_training", "Transfert", "Transfer training", ("transfer training", "bed transfer", "entraînement au transfert")),
    ("positioning", "Positionnement", "Positioning", ("patient positioning", "positionnement")),
    ("secondary_complications", "Prévention des complications secondaires", "Secondary complications prevention",
     ("secondary complications prevention", "complications secondaires")),
]

_ASSESSMENTS = [
    ("fugl_meyer", "Fugl-Meyer Assessment", "Fugl-Meyer Assessment", ("fugl-meyer assessment", "fugl meyer")),
    ("nihss", "NIH Stroke Scale", "NIH Stroke Scale", ("nih stroke scale", "nihss")),
    ("modified_ashworth", "Modified Ashworth Scale", "Modified Ashworth Scale", ("modified ashworth scale",)),
    ("tardieu_scale", "Tardieu Scale", "Tardieu Scale", ("tardieu scale",)),
    ("berg_balance_neuro", "Berg Balance Scale", "Berg Balance Scale", ("berg balance scale",)),
    ("mini_bestest_neuro", "Mini-BESTest", "Mini-BESTest", ("mini-bestest",)),
    ("functional_gait_assessment_neuro", "Functional Gait Assessment", "Functional Gait Assessment",
     ("functional gait assessment",)),
    ("dynamic_gait_index_neuro", "Dynamic Gait Index", "Dynamic Gait Index", ("dynamic gait index",)),
    ("six_min_walk", "6-Minute Walk Test", "6-Minute Walk Test", ("6-minute walk test", "six minute walk test")),
    ("ten_meter_walk", "10-Meter Walk Test", "10-Meter Walk Test", ("10-meter walk test", "ten metre walk test")),
    ("tug_neuro", "Timed Up and Go", "Timed Up and Go", ("timed up and go",)),
    ("five_times_sit_stand", "Five Times Sit to Stand", "Five Times Sit to Stand",
     ("five times sit to stand", "5 times sit to stand")),
    ("trunk_impairment_scale", "Trunk Impairment Scale", "Trunk Impairment Scale", ("trunk impairment scale",)),
    ("fim", "Functional Independence Measure", "Functional Independence Measure",
     ("functional independence measure", "fim scale")),
    ("stroke_impact_scale", "Stroke Impact Scale", "Stroke Impact Scale", ("stroke impact scale",)),
    ("pdq39", "Parkinson's Disease Questionnaire", "Parkinson's Disease Questionnaire",
     ("parkinson's disease questionnaire", "pdq-39")),
    ("updrs", "UPDRS / MDS-UPDRS", "UPDRS / MDS-UPDRS", ("updrs", "mds-updrs")),
    ("fatigue_scales_neuro", "Échelles de fatigue", "Fatigue scales", ("fatigue severity scale", "échelle de fatigue")),
    ("fall_risk_scales", "Échelles de risque de chute", "Fall risk scales", ("fall risk scale", "échelle de risque de chute")),
]

NEUROLOGY_TERMS: list[TaxonomyTerm] = [
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.PATHOLOGY, SUBSPECIALTY, kw) for id_, fr, en, kw in _PATHOLOGIES],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.INTERVENTION, SUBSPECIALTY, kw) for id_, fr, en, kw in _CONCEPTS],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.ASSESSMENT, SUBSPECIALTY, kw) for id_, fr, en, kw in _ASSESSMENTS],
]

COVERAGE_TOPICS: tuple[str, ...] = (
    "stroke", "traumatic_brain_injury", "spinal_cord_injury", "multiple_sclerosis",
    "parkinsons_disease", "cerebral_palsy", "peripheral_neuropathy", "guillain_barre",
    "ataxia_neuro", "spasticity", "gait_disorders_neuro", "balance_disorders_neuro",
)
