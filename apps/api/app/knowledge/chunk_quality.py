"""Score de qualité heuristique d'un chunk (section 19 du cahier des
charges « provenance/versioning/chunks »).

Volontairement simple et déterministe (pas de LLM) : un score bas est un
signal à vérifier, jamais une décision automatique de suppression — voir
`app.knowledge.clean_chunks`, qui ne fait que désactiver, jamais supprimer.
"""

from __future__ import annotations

import re

_MIN_MEANINGFUL_WORDS = 12

_BOILERPLATE_PATTERNS = [
    re.compile(r"^\s*page\s+\d+\s*$", re.IGNORECASE),
    re.compile(r"^\s*©?\s*copyright\b", re.IGNORECASE),
    re.compile(r"^\s*all rights reserved\b", re.IGNORECASE),
    re.compile(r"^\s*table of contents\s*$", re.IGNORECASE),
    re.compile(r"^\s*references?\s*$", re.IGNORECASE),
    re.compile(r"^\s*bibliograph(y|ie)\s*$", re.IGNORECASE),
    re.compile(r"^\s*(issn|doi)\s*[:.]", re.IGNORECASE),
    re.compile(r"^\s*https?://\S+\s*$"),
    re.compile(r"^\s*\[?\d+\]?\s*$"),  # numéro de page/référence isolé
]

_CLINICAL_KEYWORDS = (
    "recommand", "recommend", "dosage", "dose", "contre-indication", "contraindicat",
    "sensib", "sensitiv", "specific", "spécific", "red flag", "drapeau rouge",
    "diagnos", "traitement", "treatment", "exercice", "exercise", "précaution", "precaution",
    "rééducation", "rehabilitation", "manœuvre", "maneuver", "critère", "criteria",
)


def is_boilerplate_line(text: str) -> bool:
    stripped = text.strip()
    return any(p.match(stripped) for p in _BOILERPLATE_PATTERNS)


def score_chunk(content: str) -> float:
    """Retourne un score entre 0.0 (probablement inutile à l'embedding) et
    1.0 (contenu clinique substantiel). Purement lexical/structurel — ne
    juge jamais la véracité ou la pertinence clinique du contenu.
    """
    stripped = content.strip()
    if not stripped:
        return 0.0
    if is_boilerplate_line(stripped):
        return 0.0

    words = stripped.split()
    word_count = len(words)

    score = 0.5  # base neutre

    if word_count < _MIN_MEANINGFUL_WORDS:
        score -= 0.35
    elif word_count >= 60:
        score += 0.15

    lowered = stripped.lower()
    keyword_hits = sum(1 for kw in _CLINICAL_KEYWORDS if kw in lowered)
    score += min(0.35, keyword_hits * 0.08)

    # Beaucoup de lignes courtes = souvent une liste de références/menu de
    # navigation plutôt qu'un paragraphe clinique continu.
    lines = [line for line in stripped.splitlines() if line.strip()]
    if len(lines) >= 4:
        short_lines = sum(1 for line in lines if len(line.split()) <= 4)
        if short_lines / len(lines) > 0.6:
            score -= 0.25

    # Ratio de caractères non alphabétiques anormalement élevé (texte
    # corrompu, tableau de chiffres bruts...).
    alpha_chars = sum(1 for c in stripped if c.isalpha())
    if len(stripped) > 0 and alpha_chars / len(stripped) < 0.5:
        score -= 0.2

    return max(0.0, min(1.0, round(score, 3)))
