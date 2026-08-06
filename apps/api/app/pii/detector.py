"""Détection et anonymisation des données identifiantes.

Ce module s'exécute *avant* tout envoi au LLM et *avant* tout stockage
(section 4 du cahier des charges). Il ne doit jamais persister le texte
brut : c'est la responsabilité de l'appelant de ne conserver que
`AnonymizationResult.cleaned_text` (et seulement si `blocked` est faux).

Approche volontairement déterministe (regex + heuristiques contextuelles),
sans appel réseau ni LLM, pour rester rapide, auditable et fonctionner
même hors-ligne. Elle privilégie le rappel (mieux vaut sur-détecter) sur
la précision, conformément au principe de prudence du produit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class RiskLevel(str, Enum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def rank(self) -> int:
        return {"none": 0, "low": 1, "medium": 2, "high": 3}[self.value]


_RANK_TO_LEVEL = {0: RiskLevel.NONE, 1: RiskLevel.LOW, 2: RiskLevel.MEDIUM, 3: RiskLevel.HIGH}


@dataclass
class PIIMatch:
    category: str
    tag: str
    start: int
    end: int
    risk: RiskLevel
    rule: str


@dataclass
class AnonymizationResult:
    original_length: int
    cleaned_text: str
    matches: list[PIIMatch] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.NONE
    blocked: bool = False

    @property
    def categories(self) -> list[str]:
        # Ordre stable, sans doublons.
        seen: list[str] = []
        for m in self.matches:
            if m.category not in seen:
                seen.append(m.category)
        return seen

    @property
    def has_detections(self) -> bool:
        return len(self.matches) > 0


# ---------------------------------------------------------------------------
# Vocabulaire d'exclusion pour réduire les faux positifs sur les heuristiques
# de noms (mots courants qui suivent "patient(e)" sans être des noms propres).
# ---------------------------------------------------------------------------
_NON_NAME_WORDS = {
    "adulte", "adulte.", "âgé", "âgée", "age", "jeune", "sportif", "sportive",
    "actif", "active", "de", "du", "présentant", "presentant", "avec", "sans",
    "souffrant", "suivi", "suivie", "vu", "vue", "connu", "connue", "amateur",
    "professionnel", "professionnelle", "receveur", "receveuse", "obèse",
    "diabétique", "hypertendu", "hypertendue", "fumeur", "fumeuse", "victime",
}

_TITLE_NAME_RE = re.compile(
    r"\b(?:M\.|Mme\.?|Mlle\.?|Monsieur|Madame|Docteur|Dr\.?)\s+"
    r"([A-ZÀ-Ý][a-zà-ÿ'’\-]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ'’\-]+)?)",
    re.UNICODE,
)

_KEYWORD_NAME_RE = re.compile(
    r"\b(?:s['’]appelle|nommé\(?e?\)?|prénommé\(?e?\)?|répond au nom de|"
    r"dossier de|patient\(?e?\)?\s+nommé\(?e?\)?)\s+"
    r"([A-ZÀ-Ý][a-zà-ÿ'’\-]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ'’\-]+)?)",
    re.UNICODE | re.IGNORECASE,
)

_PATIENT_CAPITALIZED_RE = re.compile(
    r"\b(?:patient|patiente|monsieur|madame)\s+([A-ZÀ-Ý][a-zà-ÿ'’\-]{2,})\b"
)

_RELATIVE_NAME_RE = re.compile(
    r"\b(?:sa femme|son mari|son (?:fils|père|frère)|sa (?:fille|mère|sœur|soeur)|"
    r"son conjoint|sa conjointe)\s*,?\s*(?:s['’]appelle|nommé\(?e?\)?)?\s*"
    r"([A-ZÀ-Ý][a-zà-ÿ'’\-]+)",
    re.UNICODE | re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")

_PHONE_RE = re.compile(
    r"(?:\+33[\s.-]?|0)[1-9](?:[\s.-]?\d{2}){4}\b"
)

# Numéro de sécurité sociale (NIR) français : 13 ou 15 chiffres, espaces tolérés.
_NIR_RE = re.compile(
    r"\b[12]\s?\d{2}\s?(?:0[1-9]|1[0-2]|20)\s?(?:\d{2}|2[AB]|97)\s?\d{3}\s?\d{3}(?:\s?\d{2})?\b"
)

_NUMERIC_DATE_RE = re.compile(
    r"\b(0?[1-9]|[12]\d|3[01])[/\-.](0?[1-9]|1[0-2])[/\-.](\d{4}|\d{2})\b"
)

_MONTHS = (
    "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|"
    "septembre|octobre|novembre|décembre|decembre"
)
_WRITTEN_DATE_RE = re.compile(
    rf"\b(0?[1-9]|[12]\d|3[01])\s+(?:{_MONTHS})\s+(\d{{4}})\b", re.IGNORECASE
)

_BIRTHDATE_CONTEXT_RE = re.compile(
    r"\b(?:né\(?e?\)?\s+le|date\s+de\s+naissance\s*:?|d\.?d\.?n\.?)\s*", re.IGNORECASE
)

_STREET_RE = re.compile(
    r"\b\d{1,4}\s?(?:bis|ter)?[,]?\s+(?:rue|avenue|av\.|boulevard|bd\.?|allée|allee|"
    r"impasse|chemin|place|route|quai|square|villa)\s+[A-Za-zÀ-ÿ0-9'’.\- ]{2,60}",
    re.IGNORECASE,
)

_POSTAL_CODE_RE = re.compile(r"\b(?:0[1-9]|[1-8]\d|9[0-5]|97[1-6])\d{3}\b")

_CITY_CONTEXT_RE = re.compile(
    r"\b(?:habite\s+à|réside\s+à|reside\s+a|domicilié\(?e?\)?\s+à|domicile\s*:?\s*à)\s+"
    r"([A-ZÀ-Ý][a-zà-ÿ'’\-]+(?:[\s-][A-ZÀ-Ý][a-zà-ÿ'’\-]+)*)",
    re.IGNORECASE,
)

_ESTABLISHMENT_RE = re.compile(
    r"\b(?:travaille\s+(?:chez|à|au sein de)|employé\(?e?\)?\s+(?:chez|de|par)|"
    r"salarié\(?e?\)?\s+(?:chez|de))\s+([A-ZÀ-Ý][A-Za-zÀ-ÿ0-9'’.\- ]{2,60})",
    re.IGNORECASE,
)

_DOSSIER_ID_CONTEXT_RE = re.compile(
    r"\b(?:dossier|identifiant|référence patient|reference patient|IPP|NIP|"
    r"n°|numéro|numero)\s*:?\s*(?:n°|#)?\s*(\d[\d\s\-]{4,20}\d)",
    re.IGNORECASE,
)

_GENERIC_LONG_DIGITS_RE = re.compile(r"\b\d[\d \-]{7,20}\d\b")


def _add(matches: list[PIIMatch], category: str, tag: str, m: re.Match, risk: RiskLevel, rule: str,
         group: int = 0) -> None:
    matches.append(
        PIIMatch(category=category, tag=tag, start=m.start(group), end=m.end(group), risk=risk, rule=rule)
    )


def _detect(text: str) -> list[PIIMatch]:
    matches: list[PIIMatch] = []

    for m in _EMAIL_RE.finditer(text):
        _add(matches, "email", "[EMAIL_SUPPRIMÉ]", m, RiskLevel.HIGH, "email")

    for m in _PHONE_RE.finditer(text):
        _add(matches, "telephone", "[TÉLÉPHONE_SUPPRIMÉ]", m, RiskLevel.HIGH, "phone")

    for m in _NIR_RE.finditer(text):
        _add(matches, "identifiant", "[IDENTIFIANT_SUPPRIMÉ]", m, RiskLevel.HIGH, "nir")

    for m in _NUMERIC_DATE_RE.finditer(text):
        _add(matches, "date", "[DATE_SUPPRIMÉE]", m, RiskLevel.HIGH, "numeric_date")

    for m in _WRITTEN_DATE_RE.finditer(text):
        _add(matches, "date", "[DATE_SUPPRIMÉE]", m, RiskLevel.HIGH, "written_date")

    for m in _STREET_RE.finditer(text):
        _add(matches, "adresse", "[ADRESSE_SUPPRIMÉE]", m, RiskLevel.HIGH, "street")

    for m in _POSTAL_CODE_RE.finditer(text):
        _add(matches, "adresse", "[ADRESSE_SUPPRIMÉE]", m, RiskLevel.MEDIUM, "postal_code")

    for m in _CITY_CONTEXT_RE.finditer(text):
        _add(matches, "adresse", "[ADRESSE_SUPPRIMÉE]", m, RiskLevel.MEDIUM, "city_context", group=1)

    for m in _TITLE_NAME_RE.finditer(text):
        _add(matches, "nom", "[NOM_SUPPRIMÉ]", m, RiskLevel.HIGH, "title_name", group=0)

    for m in _KEYWORD_NAME_RE.finditer(text):
        _add(matches, "nom", "[NOM_SUPPRIMÉ]", m, RiskLevel.HIGH, "keyword_name", group=1)

    for m in _RELATIVE_NAME_RE.finditer(text):
        _add(matches, "nom", "[NOM_SUPPRIMÉ]", m, RiskLevel.HIGH, "relative_name", group=1)

    for m in _PATIENT_CAPITALIZED_RE.finditer(text):
        word = m.group(1)
        if word.lower().rstrip(".") in _NON_NAME_WORDS:
            continue
        _add(matches, "nom", "[NOM_SUPPRIMÉ]", m, RiskLevel.MEDIUM, "patient_capitalized", group=1)

    for m in _ESTABLISHMENT_RE.finditer(text):
        _add(matches, "etablissement", "[ÉTABLISSEMENT_SUPPRIMÉ]", m, RiskLevel.MEDIUM,
             "establishment", group=1)

    for m in _DOSSIER_ID_CONTEXT_RE.finditer(text):
        _add(matches, "identifiant", "[IDENTIFIANT_SUPPRIMÉ]", m, RiskLevel.HIGH,
             "dossier_context", group=1)

    for m in _GENERIC_LONG_DIGITS_RE.finditer(text):
        _add(matches, "identifiant", "[IDENTIFIANT_SUPPRIMÉ]", m, RiskLevel.MEDIUM, "generic_digits")

    return matches


def _resolve_overlaps(matches: list[PIIMatch]) -> list[PIIMatch]:
    """Garde, pour toute zone qui se chevauche, le match au risque le plus élevé
    puis au span le plus large, afin d'éviter les remplacements partiels incohérents.
    """
    ordered = sorted(matches, key=lambda m: (-m.risk.rank, -(m.end - m.start), m.start))
    kept: list[PIIMatch] = []
    occupied: list[tuple[int, int]] = []
    for m in ordered:
        if any(not (m.end <= s or m.start >= e) for s, e in occupied):
            continue
        kept.append(m)
        occupied.append((m.start, m.end))
    return sorted(kept, key=lambda m: m.start)


def anonymize(text: str) -> AnonymizationResult:
    """Analyse `text`, retourne une version nettoyée et le niveau de risque.

    Ne jamais faire fuiter `text` (l'original) en dehors de cette fonction :
    ni logs, ni exceptions, ni retour dans `AnonymizationResult`.
    """
    raw_matches = _detect(text)
    kept_matches = _resolve_overlaps(raw_matches)

    overall_rank = max((m.risk.rank for m in kept_matches), default=0)
    overall_risk = _RANK_TO_LEVEL[overall_rank]
    blocked = overall_risk == RiskLevel.HIGH

    if blocked:
        # Par prudence, on ne construit même pas de version "nettoyée" utilisable :
        # le professionnel doit reformuler. On ne renvoie qu'un texte neutre.
        return AnonymizationResult(
            original_length=len(text),
            cleaned_text="",
            matches=kept_matches,
            risk_level=overall_risk,
            blocked=True,
        )

    cleaned_parts: list[str] = []
    cursor = 0
    for m in kept_matches:
        cleaned_parts.append(text[cursor:m.start])
        cleaned_parts.append(m.tag)
        cursor = m.end
    cleaned_parts.append(text[cursor:])
    cleaned_text = "".join(cleaned_parts)

    return AnonymizationResult(
        original_length=len(text),
        cleaned_text=cleaned_text,
        matches=kept_matches,
        risk_level=overall_risk,
        blocked=False,
    )
