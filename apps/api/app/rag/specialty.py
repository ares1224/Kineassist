"""Détection heuristique de la spécialité clinique probable (section 7/9, étape 2-3).

Approche par mots-clés déterministe, utilisée pour orienter le filtrage
par métadonnées lors de la recherche hybride et pour la journalisation
(`retrieval_events.specialty_detected`). Ne remplace pas un classifieur
entraîné — un futur incrément pourra brancher un modèle dédié derrière
la même interface `detect_specialty`.
"""

from __future__ import annotations

import re

SPECIALTIES: dict[str, list[str]] = {
    "musculosquelettique": ["tendinite", "entorse", "lombalgie", "cervicalgie", "arthrose", "muscle", "articulation"],
    "traumatologie": ["fracture", "traumatisme", "chute", "accident", "luxation", "entorse grave"],
    "orthopedie": ["prothèse", "chirurgie orthopédique", "ligamentoplastie", "ostéosynthèse"],
    "rhumatologie": ["polyarthrite", "spondylarthrite", "rhumatisme", "arthrite"],
    "neurologie": ["avc", "hémiplégie", "sclérose en plaques", "parkinson", "neuropathie", "paralysie"],
    "pediatrie": ["enfant", "nourrisson", "bébé", "pédiatrique", "adolescent"],
    "geriatrie": ["personne âgée", "âgé", "chute du sujet âgé", "perte d'autonomie"],
    "sport": ["sportif", "sportive", "entraînement", "compétition", "reprise du sport"],
    "cardiorespiratoire": ["bpco", "insuffisance cardiaque", "essoufflement", "asthme", "respiratoire"],
    "reanimation": ["réanimation", "soins intensifs", "ventilation mécanique", "unité de soins critiques"],
    "vestibulaire": ["vertige", "vestibulaire", "équilibre", "nystagmus"],
    "maxillo_faciale": ["mâchoire", "articulation temporo-mandibulaire", "maxillo-facial"],
    "pelvi_perineologie": ["périnée", "incontinence", "pelvien", "post-partum", "prolapsus"],
    "oncologie": ["cancer", "chimiothérapie", "radiothérapie", "oncologique", "tumeur"],
    "lymphologie": ["lymphœdème", "lymphoedeme", "ganglion", "curage ganglionnaire"],
    "brulologie": ["brûlure", "brulure", "greffe de peau"],
    "amputation_appareillage": ["amputation", "prothèse de membre", "appareillage"],
    "douleur_persistante": ["douleur chronique", "douleur persistante", "syndrome douloureux"],
    "reeducation_main": ["main", "poignet", "doigt", "préhension"],
    "sante_travail": ["travail", "poste de travail", "ergonomie", "reprise professionnelle"],
    "readaptation_fonctionnelle": ["réadaptation", "autonomie fonctionnelle", "rééducation fonctionnelle"],
}


def detect_specialty(text: str) -> tuple[str | None, float]:
    lowered = text.lower()
    best_specialty: str | None = None
    best_score = 0
    for specialty, keywords in SPECIALTIES.items():
        score = sum(1 for kw in keywords if re.search(re.escape(kw), lowered))
        if score > best_score:
            best_score = score
            best_specialty = specialty
    confidence = min(1.0, best_score / 3) if best_specialty else 0.0
    return best_specialty, confidence
