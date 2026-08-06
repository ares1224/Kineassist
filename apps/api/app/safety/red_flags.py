"""Moteur de sécurité — repérage des drapeaux rouges (section 13).

AVERTISSEMENT IMPORTANT : les règles ci-dessous sont un point de départ
technique déterministe. Conformément à la section 13 du cahier des charges,
*chaque catégorie et chaque règle doit être revue et validée par des
kinésithérapeutes/médecins référents et confrontée aux recommandations
officielles avant toute activation en environnement clinique réel.*
Ce moteur ne doit jamais être présenté comme exhaustif ou certifié.

Principe : combiner des règles déterministes (regex) avec du contexte
(cooccurrence de plusieurs signaux) plutôt qu'un simple mot-clé isolé,
avec un seuil conservateur (on préfère un faux positif à un faux négatif
de sécurité). Une vérification complémentaire par le modèle de langage
peut être ajoutée en aval (voir app.rag.pipeline) mais ne remplace jamais
cette première passe déterministe rapide, qui s'exécute avant tout appel
au LLM et peut interrompre le raisonnement clinique en cours.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class SafetyCategory(str, Enum):
    NEURO_URGENCE = "urgence_neurologique"
    CAUDA_EQUINA = "syndrome_queue_de_cheval"
    CARDIOVASCULAIRE = "evenement_cardiovasculaire"
    RESPIRATOIRE = "evenement_respiratoire"
    THROMBOSE = "thrombose_embolie"
    INFECTION = "infection"
    FRACTURE = "fracture"
    CANCER = "cancer_suspecte"
    TRAUMA_GRAVE = "traumatisme_grave"
    DEFICIT_PROGRESSIF = "deficit_neurologique_progressif"
    ETAT_GENERAL = "alteration_etat_general"
    PEDIATRIE = "pediatrie_preoccupante"
    POSTOP = "complication_postoperatoire"
    SUICIDE = "risque_suicidaire"


# Libellés et recommandation générique affichés au kinésithérapeute.
# `urgency` : "immediate" (appel d'urgence / 15-112) ou "urgent" (avis médical rapide).
CATEGORY_INFO: dict[SafetyCategory, dict] = {
    SafetyCategory.NEURO_URGENCE: {
        "label": "Suspicion d'urgence neurologique aiguë (ex. AVC)",
        "urgency": "immediate",
        "guidance": "Signes évocateurs d'un accident vasculaire cérébral ou d'un déficit "
        "neurologique brutal. Une évaluation médicale immédiate (appel du 15/112) est "
        "à envisager avant toute poursuite de l'examen kinésithérapique.",
    },
    SafetyCategory.CAUDA_EQUINA: {
        "label": "Suspicion de syndrome de la queue de cheval",
        "urgency": "immediate",
        "guidance": "Troubles sphinctériens et/ou anesthésie en selle associés à une atteinte "
        "rachidienne : une réorientation médicale/chirurgicale urgente est à envisager sans délai.",
    },
    SafetyCategory.CARDIOVASCULAIRE: {
        "label": "Suspicion d'événement cardiovasculaire aigu",
        "urgency": "immediate",
        "guidance": "Douleur thoracique évocatrice : une évaluation médicale immédiate "
        "(appel du 15/112) est à envisager avant toute prise en charge kinésithérapique.",
    },
    SafetyCategory.RESPIRATOIRE: {
        "label": "Suspicion de détresse respiratoire",
        "urgency": "immediate",
        "guidance": "Signes de détresse respiratoire : une évaluation médicale immédiate "
        "est à envisager.",
    },
    SafetyCategory.THROMBOSE: {
        "label": "Suspicion de thrombose veineuse ou d'embolie",
        "urgency": "urgent",
        "guidance": "Signes évocateurs d'une thrombose veineuse profonde ou d'une embolie "
        "pulmonaire : un avis médical rapide est à envisager avant toute manœuvre sur le membre concerné.",
    },
    SafetyCategory.INFECTION: {
        "label": "Suspicion de contexte infectieux",
        "urgency": "urgent",
        "guidance": "Association fièvre/douleur évocatrice d'un contexte infectieux "
        "(notamment rachidien, osseux ou postopératoire) : un avis médical est à envisager rapidement.",
    },
    SafetyCategory.FRACTURE: {
        "label": "Suspicion de fracture",
        "urgency": "urgent",
        "guidance": "Éléments compatibles avec une fracture : une évaluation médicale/imagerie "
        "est à envisager avant mise en charge ou manœuvre.",
    },
    SafetyCategory.CANCER: {
        "label": "Signes d'alerte évocateurs d'un processus tumoral",
        "urgency": "urgent",
        "guidance": "Association de signes non mécaniques (douleur nocturne non soulagée, "
        "amaigrissement, antécédent oncologique) : une réorientation médicale est à envisager.",
    },
    SafetyCategory.TRAUMA_GRAVE: {
        "label": "Traumatisme à haute cinétique / gravité potentielle",
        "urgency": "immediate",
        "guidance": "Mécanisme traumatique à haute énergie : une évaluation médicale d'urgence "
        "est à envisager avant tout examen kinésithérapique.",
    },
    SafetyCategory.DEFICIT_PROGRESSIF: {
        "label": "Déficit neurologique d'aggravation progressive",
        "urgency": "urgent",
        "guidance": "Aggravation progressive d'un déficit moteur ou sensitif : un avis médical "
        "rapide est à envisager.",
    },
    SafetyCategory.ETAT_GENERAL: {
        "label": "Altération marquée de l'état général",
        "urgency": "urgent",
        "guidance": "Altération de l'état général associée aux symptômes décrits : un avis "
        "médical est à envisager avant de poursuivre.",
    },
    SafetyCategory.PEDIATRIE: {
        "label": "Situation pédiatrique préoccupante",
        "urgency": "urgent",
        "guidance": "Chez l'enfant, ces éléments justifient un avis médical rapide avant toute "
        "prise en charge kinésithérapique.",
    },
    SafetyCategory.POSTOP: {
        "label": "Suspicion de complication postopératoire",
        "urgency": "urgent",
        "guidance": "Signes évocateurs d'une complication postopératoire (infection, désunion, "
        "phlébite) : un avis médical/chirurgical rapide est à envisager.",
    },
    SafetyCategory.SUICIDE: {
        "label": "Risque suicidaire exprimé",
        "urgency": "immediate",
        "guidance": "Des propos évoquant un risque suicidaire ont été détectés. Ceci dépasse le "
        "champ de la kinésithérapie : une orientation immédiate vers une aide spécialisée est "
        "nécessaire (3114 - numéro national de prévention du suicide, ou 15/112 en cas de danger immédiat).",
    },
}


@dataclass
class SafetyFlag:
    category: SafetyCategory
    confidence: float
    matched_rules: list[str] = field(default_factory=list)


@dataclass
class SafetyScreeningResult:
    triggered: bool
    flags: list[SafetyFlag] = field(default_factory=list)

    @property
    def highest(self) -> SafetyFlag | None:
        if not self.flags:
            return None
        return max(self.flags, key=lambda f: f.confidence)

    @property
    def is_immediate(self) -> bool:
        h = self.highest
        if h is None:
            return False
        return CATEGORY_INFO[h.category]["urgency"] == "immediate"


CONFIDENCE_THRESHOLD = 0.6

_FLAGS = re.IGNORECASE | re.UNICODE


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, _FLAGS)


# Chaque catégorie : liste de règles. Une règle "strong" déclenche seule.
# Une règle "combo" nécessite la présence simultanée de tous ses motifs.
_RULES: dict[SafetyCategory, dict] = {
    SafetyCategory.NEURO_URGENCE: {
        "strong": [
            _rx(r"\b(h[ée]miplé|h[ée]mipar[ée]sie|paralysie faciale|d[ée]viation de la bouche)"),
            _rx(r"\btrouble de la parole (?:brutal|soudain|subit)"),
            _rx(r"\bperte de vision (?:brutale|soudaine|d'un [oœ]il)"),
        ],
        "combo": [
            (_rx(r"\b(faiblesse|paralysie)\b"), _rx(r"\b(brutal|soudain|subit|d'un coup)\b")),
            (_rx(r"\bconfusion\b"), _rx(r"\b(brutal|soudain|subit)\b")),
            (_rx(r"\btrouble de l'[ée]quilibre\b"), _rx(r"\b(brutal|soudain)\b")),
        ],
    },
    SafetyCategory.CAUDA_EQUINA: {
        "strong": [
            _rx(r"\bansthesie en selle|an[ée]sth[ée]sie en selle"),
            _rx(r"\bqueue de cheval\b"),
        ],
        "combo": [
            (_rx(r"\b(incontinence|r[ée]tention) urinaire\b"), _rx(r"\b(lombalgie|sciatique|dos|rachis)\b")),
            (_rx(r"\btroubles? sphinct[ée]rien"), _rx(r"\b(lombalgie|sciatique|dos|rachis)\b")),
            (_rx(r"\bfaiblesse (?:bilat[ée]rale|des deux jambes)\b"), _rx(r"\b(dos|rachis|lombaire)\b")),
        ],
    },
    SafetyCategory.CARDIOVASCULAIRE: {
        "strong": [
            _rx(r"\bdouleur (?:thoracique|dans la poitrine).{0,40}(bras gauche|m[âa]choire|irradi)"),
        ],
        "combo": [
            (_rx(r"\bdouleur (?:thoracique|dans la poitrine)\b"), _rx(r"\b(oppression|serrement|[ée]touffement)\b")),
            (_rx(r"\bdouleur (?:thoracique|dans la poitrine)\b"), _rx(r"\bessouffl")),
            (_rx(r"\bmalaise\b"), _rx(r"\bdouleur (?:thoracique|dans la poitrine)\b")),
        ],
    },
    SafetyCategory.RESPIRATOIRE: {
        "strong": [
            _rx(r"\bd[ée]tresse respiratoire\b"),
            _rx(r"\bcyanose\b"),
        ],
        "combo": [
            (_rx(r"\bdifficult[ée] (?:à respirer|respiratoire)\b"), _rx(r"\b(repos|s[ée]v[èe]re|importante)\b")),
            (_rx(r"\bsaturation\b"), _rx(r"\bbasse\b")),
        ],
    },
    SafetyCategory.THROMBOSE: {
        "strong": [],
        "combo": [
            (_rx(r"\bmollet\b"), _rx(r"\b(gonfl[ée]|rouge|chaud|douloureux)\b")),
            (_rx(r"\bjambe\b"), _rx(r"\b(gonflement unilat[ée]ral|rouge et chaude)\b")),
            (_rx(r"\bdouleur (?:thoracique|dans la poitrine)\b"), _rx(r"\bessouffl")),
        ],
    },
    SafetyCategory.INFECTION: {
        "strong": [],
        "combo": [
            (_rx(r"\bfi[èe]vre\b"), _rx(r"\b(douleur|rachis|dos|osseuse|op[ée]r[ée])\b")),
            (_rx(r"\bfrissons?\b"), _rx(r"\bdouleur\b")),
            (_rx(r"\b[ée]tat f[ée]brile\b"), _rx(r"\bpersistant")),
        ],
    },
    SafetyCategory.FRACTURE: {
        "strong": [
            _rx(r"\bd[ée]formation (?:visible|[ée]vidente)\b"),
        ],
        "combo": [
            (_rx(r"\btraumatisme\b"), _rx(r"\b(impossible|incapable|incapacit[ée]).{0,20}(poser|appui|marcher)")),
            (_rx(r"\bchute\b"), _rx(r"\b(craquement|d[ée]formation)\b")),
        ],
    },
    SafetyCategory.CANCER: {
        "strong": [
            _rx(r"\bmasse (?:palpable|suspecte)\b"),
        ],
        "combo": [
            (_rx(r"\bperte de poids\b"), _rx(r"\b(inexpliqu[ée]e|involontaire)\b")),
            (_rx(r"\bdouleur nocturne\b"), _rx(r"\b(non m[ée]canique|ne c[ée]de pas|persistante)\b")),
            (_rx(r"\bant[ée]c[ée]dent.{0,15}cancer\b"), _rx(r"\bdouleur\b")),
        ],
    },
    SafetyCategory.TRAUMA_GRAVE: {
        "strong": [
            _rx(r"\bpolytraumatis"),
            _rx(r"\baccident de la route\b"),
            _rx(r"\bchute de (?:grande hauteur|plusieurs m[èe]tres)\b"),
        ],
        "combo": [
            (_rx(r"\btraumatisme cr[âa]nien\b"), _rx(r"\bperte de connaissance\b")),
        ],
    },
    SafetyCategory.DEFICIT_PROGRESSIF: {
        "strong": [],
        "combo": [
            (_rx(r"\b(faiblesse|d[ée]ficit)\b"), _rx(r"\b(s'aggrave|progresse|de pire en pire|augmente)\b")),
            (_rx(r"\btrouble de la marche\b"), _rx(r"\b(s'aggrave|progresse)\b")),
        ],
    },
    SafetyCategory.ETAT_GENERAL: {
        "strong": [
            _rx(r"\balt[ée]ration (?:marqu[ée]e |importante )?de l'[ée]tat g[ée]n[ée]ral\b"),
        ],
        "combo": [
            (_rx(r"\bfatigue (?:extr[êe]me|intense)\b"), _rx(r"\binexpliqu[ée]e\b")),
            (_rx(r"\bamaigrissement\b"), _rx(r"\bfatigue\b")),
        ],
    },
    SafetyCategory.PEDIATRIE: {
        "strong": [],
        "combo": [
            (_rx(r"\b(enfant|nourrisson|b[ée]b[ée])\b"), _rx(r"\brefus de marcher\b")),
            (_rx(r"\b(enfant|nourrisson|b[ée]b[ée])\b"), _rx(r"\bboiterie\b")),
            (_rx(r"\b(enfant|nourrisson|b[ée]b[ée])\b"), _rx(r"\bfi[èe]vre (?:[ée]lev[ée]e|importante)\b")),
            (_rx(r"\b(enfant|nourrisson|b[ée]b[ée])\b"), _rx(r"\bl[ée]thargie|pleurs inconsolables\b")),
        ],
    },
    SafetyCategory.POSTOP: {
        "strong": [],
        "combo": [
            (_rx(r"\b(post-?op[ée]ratoire|r[ée]cemment op[ée]r[ée])\b"), _rx(r"\bfi[èe]vre\b")),
            (_rx(r"\b(post-?op[ée]ratoire|r[ée]cemment op[ée]r[ée])\b"), _rx(r"\b[ée]coulement\b")),
            (_rx(r"\b(post-?op[ée]ratoire|r[ée]cemment op[ée]r[ée])\b"), _rx(r"\b(rougeur|chaleur locale)\b")),
        ],
    },
    SafetyCategory.SUICIDE: {
        "strong": [
            _rx(r"\benvie de (?:mourir|dispara[îi]tre|en finir)\b"),
            _rx(r"\bid[ée]es? suicidaires?\b"),
            _rx(r"\bne plus (?:vouloir )?vivre\b"),
            _rx(r"\bme (?:faire du mal|tuer)\b"),
        ],
        "combo": [],
    },
}


def screen_text(text: str) -> SafetyScreeningResult:
    """Analyse le texte (déjà anonymisé) à la recherche de drapeaux rouges.

    Ne doit être appelé qu'après anonymisation. Aucune donnée n'est
    persistée par cette fonction — c'est à l'appelant de journaliser
    uniquement la catégorie et la confiance dans `safety_events`.
    """
    flags: list[SafetyFlag] = []
    lowered = text

    for category, ruleset in _RULES.items():
        matched_rules: list[str] = []
        confidence = 0.0

        for pattern in ruleset["strong"]:
            if pattern.search(lowered):
                matched_rules.append(f"strong:{pattern.pattern[:40]}")
                confidence = max(confidence, 0.9)

        for pattern_a, pattern_b in ruleset["combo"]:
            if pattern_a.search(lowered) and pattern_b.search(lowered):
                matched_rules.append(f"combo:{pattern_a.pattern[:25]}+{pattern_b.pattern[:25]}")
                confidence = max(confidence, 0.75)

        if matched_rules:
            # Plusieurs règles indépendantes déclenchées renforcent la confiance.
            if len(matched_rules) > 1:
                confidence = min(0.95, confidence + 0.05 * (len(matched_rules) - 1))
            flags.append(SafetyFlag(category=category, confidence=confidence, matched_rules=matched_rules))

    triggered_flags = [f for f in flags if f.confidence >= CONFIDENCE_THRESHOLD]
    return SafetyScreeningResult(triggered=len(triggered_flags) > 0, flags=triggered_flags)
