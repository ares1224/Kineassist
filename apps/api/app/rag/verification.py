"""Second passage de vérification des affirmations (section 11).

Classe chaque phrase potentiellement clinique de la réponse générée par
rapport aux passages récupérés, calcule un indicateur de confiance
interne et détermine le niveau de documentation affiché au kinésithérapeute
(jamais un pourcentage pseudo-scientifique).

Approche déterministe par recouvrement lexical (pas d'appel LLM
supplémentaire dans le MVP, pour rester rapide et déterministe/testable).
Le pipeline (`app.rag.pipeline`) peut être étendu pour ajouter un second
avis du LLM en complément, sans changer cette interface.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from app.rag.fusion import RetrievedChunk, significant_words

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_NON_CLINICAL_MARKERS = (
    "je ne dispose pas", "je peux vous aider", "pouvez-vous préciser",
    "avez-vous", "quels tests", "quelle est", "n'hésitez pas",
)

_HEDGE_PHRASES_OK = (
    "peuvent être compatibles", "reste à confronter", "ne permettent pas d'exclure",
    "à envisager si", "indique que", "selon la source",
)

_FORBIDDEN_ABSOLUTE_PHRASES = (
    "le patient a forcément", "il s'agit certainement", "aucun risque n'existe",
    "vous pouvez exclure", "c'est certainement", "sans aucun doute",
)


class ClaimStatus(str, Enum):
    SUPPORTED = "soutenue"
    PARTIALLY_SUPPORTED = "partiellement_soutenue"
    UNSUPPORTED = "non_soutenue"
    CONTRADICTORY = "contradictoire"
    CITATION_MISSING = "citation_manquante"
    NON_CLINICAL = "non_clinique"


_CITATION_MARKER_RE = re.compile(r"\[(\d{1,2})\]")


class DocumentationLevel(str, Enum):
    SOLID = "solid"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    CONTRADICTORY = "contradictory"


@dataclass
class ClaimVerdict:
    sentence: str
    status: ClaimStatus
    supporting_chunk_ids: list[str]
    overlap_ratio: float


@dataclass
class VerificationReport:
    claims: list[ClaimVerdict]
    documentation_level: DocumentationLevel
    unsupported_count: int
    has_forbidden_absolute_language: bool
    citation_missing_count: int = 0


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]


def _looks_non_clinical(sentence: str) -> bool:
    lowered = sentence.lower()
    return any(marker in lowered for marker in _NON_CLINICAL_MARKERS)


def _claim_status(sentence: str, chunks: list[RetrievedChunk]) -> ClaimVerdict:
    if _looks_non_clinical(sentence):
        return ClaimVerdict(sentence, ClaimStatus.NON_CLINICAL, [], 0.0)

    # Une citation qui ne correspond à aucun passage réellement récupéré
    # (numéro fabriqué ou hors bornes) invalide l'affirmation entière,
    # indépendamment de tout recouvrement lexical par ailleurs (section 20 :
    # « toute citation ne correspondant pas à un chunk récupéré doit
    # provoquer la suppression de l'affirmation »).
    cited_numbers = {int(n) for n in _CITATION_MARKER_RE.findall(sentence)}
    if cited_numbers and not cited_numbers.issubset(set(range(1, len(chunks) + 1))):
        return ClaimVerdict(sentence, ClaimStatus.CITATION_MISSING, [], 0.0)

    sentence_words = significant_words(sentence)
    if not sentence_words:
        return ClaimVerdict(sentence, ClaimStatus.NON_CLINICAL, [], 0.0)

    best_ratio = 0.0
    best_chunk_ids: list[str] = []
    supporting: list[tuple[str, float]] = []

    for chunk in chunks:
        chunk_words = significant_words(chunk.content)
        if not chunk_words:
            continue
        overlap = sentence_words & chunk_words
        ratio = len(overlap) / len(sentence_words)
        if ratio > 0.15:
            supporting.append((chunk.chunk_id, ratio))
        if ratio > best_ratio:
            best_ratio = ratio

    supporting.sort(key=lambda x: -x[1])
    best_chunk_ids = [cid for cid, _ in supporting[:3]]

    if best_ratio >= 0.5:
        status = ClaimStatus.SUPPORTED
    elif best_ratio >= 0.25:
        status = ClaimStatus.PARTIALLY_SUPPORTED
    elif cited_numbers:
        # Recouvrement lexical mot-à-mot faible mais citation en bornes
        # présente (déjà vérifiée ci-dessus) : cas normal d'une réponse
        # fidèlement TRADUITE depuis une source anglaise (section 13) — le
        # recouvrement lexical brut français/anglais est quasi nul par
        # construction, ce n'est pas un signe d'hallucination. On ne monte
        # jamais jusqu'à SOUTENUE sur ce seul critère (qui exige un vrai
        # recouvrement, même partiel) mais on évite de supprimer à tort une
        # traduction correctement citée.
        status = ClaimStatus.PARTIALLY_SUPPORTED
        best_chunk_ids = [
            chunks[n - 1].chunk_id for n in sorted(cited_numbers) if n - 1 < len(chunks)
        ]
    else:
        status = ClaimStatus.UNSUPPORTED

    return ClaimVerdict(sentence, status, best_chunk_ids, round(best_ratio, 3))


def verify_answer(answer: str, chunks: list[RetrievedChunk]) -> VerificationReport:
    sentences = _split_sentences(answer)
    claims = [_claim_status(s, chunks) for s in sentences]

    clinical_claims = [c for c in claims if c.status != ClaimStatus.NON_CLINICAL]
    unsupported_count = sum(
        1 for c in clinical_claims if c.status == ClaimStatus.UNSUPPORTED
    )
    citation_missing_count = sum(
        1 for c in clinical_claims if c.status == ClaimStatus.CITATION_MISSING
    )

    has_forbidden = any(
        phrase in answer.lower() for phrase in _FORBIDDEN_ABSOLUTE_PHRASES
    )

    if not clinical_claims:
        level = DocumentationLevel.INSUFFICIENT
    else:
        supported_ratio = sum(
            1 for c in clinical_claims
            if c.status in (ClaimStatus.SUPPORTED, ClaimStatus.PARTIALLY_SUPPORTED)
        ) / len(clinical_claims)
        strongly_supported_ratio = sum(
            1 for c in clinical_claims if c.status == ClaimStatus.SUPPORTED
        ) / len(clinical_claims)

        if strongly_supported_ratio >= 0.7:
            level = DocumentationLevel.SOLID
        elif supported_ratio >= 0.4:
            level = DocumentationLevel.PARTIAL
        else:
            level = DocumentationLevel.INSUFFICIENT

    return VerificationReport(
        claims=claims,
        documentation_level=level,
        unsupported_count=unsupported_count,
        has_forbidden_absolute_language=has_forbidden,
        citation_missing_count=citation_missing_count,
    )


def strip_unsupported_claims(answer: str, report: VerificationReport) -> str:
    """Retire les phrases non soutenues d'une réponse (section 11)."""
    _dropped = {ClaimStatus.UNSUPPORTED, ClaimStatus.CONTRADICTORY, ClaimStatus.CITATION_MISSING}
    kept_sentences = [c.sentence for c in report.claims if c.status not in _dropped]
    if not kept_sentences:
        return (
            "Je ne dispose pas de suffisamment d'éléments fiables dans la base "
            "documentaire pour soutenir une conclusion. Je peux vous aider à préciser "
            "la situation clinique ou à identifier les informations manquantes."
        )
    return " ".join(kept_sentences)
