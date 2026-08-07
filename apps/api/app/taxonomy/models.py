"""Types communs aux taxonomies documentaires (section 11/13/14 du cahier
des charges « base de connaissances »).

Ces taxonomies servent à classer les *documents/candidats* acquis (titres,
résumés, termes MeSH — souvent en anglais), pas les messages des patients en
français : elles sont donc volontairement bilingues et beaucoup plus
détaillées que `app.rag.specialty` (qui détecte la spécialité probable d'un
message clinique côté conversation).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class TaxonomyCategory(str, Enum):
    PATHOLOGY = "pathology"
    ANATOMY_PHYSIOLOGY = "anatomy_physiology"
    ASSESSMENT = "assessment"
    MANEUVER = "maneuver"
    INTERVENTION = "intervention"
    RED_FLAG = "red_flag"


@dataclass(frozen=True)
class TaxonomyTerm:
    """Un concept de la taxonomie, avec ses synonymes de recherche.

    `keywords` combine volontairement français et anglais : les documents
    sources sont majoritairement en anglais (PubMed/Europe PMC), les
    requêtes cliniques et le catalogue de requêtes en français ou anglais
    selon la base interrogée.
    """

    id: str
    label_fr: str
    label_en: str
    category: TaxonomyCategory
    subspecialty: str
    keywords: tuple[str, ...] = field(default_factory=tuple)
    is_red_flag: bool = False

    def all_search_terms(self) -> tuple[str, ...]:
        return (self.label_fr.lower(), self.label_en.lower(), *[k.lower() for k in self.keywords])


_WORD_BOUNDARY = r"(?<![a-zàâçéèêëîïôûùüÿñæœ0-9])"


def term_matches(term: TaxonomyTerm, haystack_lower: str) -> bool:
    return any(
        re.search(_WORD_BOUNDARY + re.escape(kw), haystack_lower)
        for kw in term.all_search_terms()
        if kw
    )


@dataclass(frozen=True)
class ClassificationResult:
    specialty: str
    subspecialty: str | None
    vestibular_priority: bool
    matched_term_ids: tuple[str, ...]
    matched_red_flags: tuple[str, ...]
