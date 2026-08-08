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

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])[ \t]+")

# Une ligne de titre/liste numérotée en markdown ("**1. Hypothèses**",
# "2. Informations manquantes", "- Origine centrale : ...") ne doit jamais
# être fragmentée par le découpage "phrase par phrase" ci-dessus : son
# point ("1.") ressemblerait sinon à une fin de phrase, produisant des
# micro-fragments ("**1.", "2.") qui, une fois certains supprimés par
# `strip_unsupported_claims`, recollaient en texte incohérent
# ("**1. 2. Hypothèses..."). Une ligne reconnue comme un marqueur de
# structure — ou simplement courte — reste une unité atomique.
_STRUCTURAL_LINE_RE = re.compile(r"^\s*(\*\*)?(\d+[.)]|[-*•])\s")
_STRUCTURAL_LINE_MAX_LEN = 100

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
    # Ligne d'origine dans la réponse brute (avant découpage) — permet à
    # `strip_unsupported_claims` de reconstituer la structure (listes,
    # titres, sauts de ligne) plutôt que d'aplatir tout le texte survivant
    # sur une seule ligne jointe par des espaces (voir section « pourquoi
    # la réponse change de mise en forme » — correction du 2026-08-08).
    line_index: int = 0


@dataclass
class VerificationReport:
    claims: list[ClaimVerdict]
    documentation_level: DocumentationLevel
    unsupported_count: int
    has_forbidden_absolute_language: bool
    citation_missing_count: int = 0


def _split_units(text: str) -> list[tuple[int, str]]:
    """Découpe le texte en unités vérifiables `(index_de_ligne, texte)`.

    Une ligne de structure markdown (titre numéroté, item de liste) ou une
    ligne courte reste une unité atomique ; seule une ligne longue de
    prose continue est subdivisée phrase par phrase. Le numéro de ligne
    d'origine est conservé pour permettre une reconstruction fidèle.
    """
    units: list[tuple[int, str]] = []
    for line_index, raw_line in enumerate(text.split("\n")):
        line = raw_line.strip()
        if not line:
            continue
        if len(line) <= _STRUCTURAL_LINE_MAX_LEN or _STRUCTURAL_LINE_RE.match(line):
            units.append((line_index, line))
        else:
            for piece in _SENTENCE_SPLIT_RE.split(line):
                piece = piece.strip()
                if piece:
                    units.append((line_index, piece))
    return units


_HEADER_MAX_LEN = 60


def _looks_non_clinical(sentence: str) -> bool:
    lowered = sentence.lower()
    if any(marker in lowered for marker in _NON_CLINICAL_MARKERS):
        return True
    # Une question posée au kinésithérapeute ("Le test de skew a-t-il été
    # réalisé ?") n'est pas une affirmation factuelle à confronter aux
    # sources — elle n'a par nature aucun recouvrement lexical avec elles
    # (ce n'est pas ce qu'elle cherche à faire) et se retrouvait supprimée
    # à tort comme "non soutenue", tronquant silencieusement la question
    # de suivi que le prompt système demande explicitement de poser
    # (corrigé le 2026-08-08 : la question discriminante de fin de réponse
    # disparaissait systématiquement).
    if lowered.rstrip().endswith("?"):
        return True
    # Un titre de section court ("**1. Hypothèses cliniques**", "**Résumé**")
    # n'est pas une affirmation clinique à vérifier contre les sources — il
    # n'a par construction aucun recouvrement lexical avec elles et serait
    # sinon supprimé à tort comme "non soutenu" (corrigé le 2026-08-08). Un
    # item de liste plus long portant un vrai contenu clinique (et
    # éventuellement une citation) continue, lui, d'être vérifié normalement.
    if _STRUCTURAL_LINE_RE.match(sentence) and len(sentence) <= _HEADER_MAX_LEN:
        return True
    return False


def _claim_status(sentence: str, chunks: list[RetrievedChunk], line_index: int = 0) -> ClaimVerdict:
    if _looks_non_clinical(sentence):
        return ClaimVerdict(sentence, ClaimStatus.NON_CLINICAL, [], 0.0, line_index)

    # Une citation qui ne correspond à aucun passage réellement récupéré
    # (numéro fabriqué ou hors bornes) invalide l'affirmation entière,
    # indépendamment de tout recouvrement lexical par ailleurs (section 20 :
    # « toute citation ne correspondant pas à un chunk récupéré doit
    # provoquer la suppression de l'affirmation »).
    cited_numbers = {int(n) for n in _CITATION_MARKER_RE.findall(sentence)}
    if cited_numbers and not cited_numbers.issubset(set(range(1, len(chunks) + 1))):
        return ClaimVerdict(sentence, ClaimStatus.CITATION_MISSING, [], 0.0, line_index)

    sentence_words = significant_words(sentence)
    if not sentence_words:
        return ClaimVerdict(sentence, ClaimStatus.NON_CLINICAL, [], 0.0, line_index)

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

    return ClaimVerdict(sentence, status, best_chunk_ids, round(best_ratio, 3), line_index)


def verify_answer(answer: str, chunks: list[RetrievedChunk]) -> VerificationReport:
    units = _split_units(answer)
    claims = [_claim_status(s, chunks, line_index) for line_index, s in units]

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
    """Retire les phrases non soutenues d'une réponse (section 11).

    Reconstruit en respectant la structure d'origine (une ligne de titre/
    liste markdown reste sur sa propre ligne, les phrases d'un même
    paragraphe restent jointes par des espaces) plutôt que d'aplatir tout
    le texte survivant sur une seule ligne — ce qui produisait des titres
    numérotés incohérents ("**1. 2. Hypothèses...") quand une phrase du
    milieu d'un paragraphe était retirée.
    """
    _dropped = {ClaimStatus.UNSUPPORTED, ClaimStatus.CONTRADICTORY, ClaimStatus.CITATION_MISSING}
    kept = [c for c in report.claims if c.status not in _dropped]
    if not kept:
        return (
            "Je ne dispose pas de suffisamment d'éléments fiables dans la base "
            "documentaire pour soutenir une conclusion. Je peux vous aider à préciser "
            "la situation clinique ou à identifier les informations manquantes."
        )

    lines: list[list[str]] = []
    current_line_index: int | None = None
    for claim in kept:
        if claim.line_index != current_line_index:
            lines.append([])
            current_line_index = claim.line_index
        lines[-1].append(claim.sentence)
    return "\n".join(" ".join(parts) for parts in lines)
