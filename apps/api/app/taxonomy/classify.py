"""Classification taxonomique d'un candidat documentaire (section 12/17).

Usage exclusif : acquisition/tagging de documents (titres, résumés, termes
MeSH, généralement en anglais). Ne doit jamais être utilisé pour classer le
message d'un patient — voir `app.rag.specialty.detect_specialty` pour cet
usage distinct.

Le LLM n'intervient jamais ici (section 22) : classification purement par
correspondance de mots-clés, déterministe et auditable.
"""

from __future__ import annotations

from app.taxonomy.models import ClassificationResult, TaxonomyTerm, term_matches
from app.taxonomy.musculoskeletal import MUSCULOSKELETAL_TERMS
from app.taxonomy.neurology import NEUROLOGY_TERMS
from app.taxonomy.vestibular import VESTIBULAR_TERMS

# Le vestibulaire est volontairement testé en premier et pèse le plus dans
# les égalités : c'est l'axe prioritaire n°1 de la campagne d'acquisition
# (section 2 du cahier des charges « base de connaissances »).
_SPECIALTY_TERMS: dict[str, list[TaxonomyTerm]] = {
    "vestibular": VESTIBULAR_TERMS,
    "neurology": NEUROLOGY_TERMS,
    "musculoskeletal": MUSCULOSKELETAL_TERMS,
}

ALL_TERMS: list[TaxonomyTerm] = [
    *VESTIBULAR_TERMS, *NEUROLOGY_TERMS, *MUSCULOSKELETAL_TERMS,
]

_TERMS_BY_ID: dict[str, TaxonomyTerm] = {t.id: t for t in ALL_TERMS}


def classify_document(
    title: str, abstract: str | None = None, mesh_terms: list[str] | None = None
) -> ClassificationResult:
    haystack = " ".join(filter(None, [title, abstract or "", " ".join(mesh_terms or [])])).lower()

    matches_by_specialty: dict[str, list[TaxonomyTerm]] = {name: [] for name in _SPECIALTY_TERMS}
    for specialty, terms in _SPECIALTY_TERMS.items():
        for term in terms:
            if term_matches(term, haystack):
                matches_by_specialty[specialty].append(term)

    # Le vestibulaire est cité en premier dans l'ordre du dict : en cas
    # d'égalité de score, `max` conserve le premier rencontré — priorité
    # implicite conforme à la répartition de la campagne (section 2).
    best_specialty = max(matches_by_specialty, key=lambda s: len(matches_by_specialty[s]))
    best_matches = matches_by_specialty[best_specialty]

    if not best_matches:
        return ClassificationResult(
            specialty="general", subspecialty=None, vestibular_priority=False,
            matched_term_ids=(), matched_red_flags=(),
        )

    pathology_matches = [t for t in best_matches if t.category.value == "pathology"]
    subspecialty = (pathology_matches[0].id if pathology_matches else best_matches[0].id)

    return ClassificationResult(
        specialty=best_specialty,
        subspecialty=subspecialty,
        vestibular_priority=best_specialty == "vestibular",
        matched_term_ids=tuple(t.id for t in best_matches),
        matched_red_flags=tuple(t.id for t in best_matches if t.is_red_flag),
    )


def term_by_id(term_id: str) -> TaxonomyTerm | None:
    return _TERMS_BY_ID.get(term_id)
