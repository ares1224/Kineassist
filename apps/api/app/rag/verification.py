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

# Un titre purement en gras sans marqueur de liste ("**Hypothèses cliniques
# en cours**", "**Ce qui manque encore**") est un cas de titre tout aussi
# légitime que "**1. Hypothèses**", mais `_STRUCTURAL_LINE_RE` ne le
# reconnaît pas (pas de chiffre/puce en tête) : il tombait dans le scoring
# de recouvrement lexical, où un titre n'a par construction aucune chance de
# matcher une source, et se faisait supprimer comme "non soutenu" — ce qui
# laissait la section suivante orpheline de son titre, ou pire, un titre
# sans aucun contenu en dessous (bug signalé le 2026-08-09 : sections
# affichées vides malgré un brouillon complet).
_BOLD_ONLY_LINE_RE = re.compile(r"^\*\*[^*]+\*\*[:\s]*$")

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

# Une phrase de synthèse finale orientant vers une réévaluation/réorientation
# médicale (ex. « réévaluation médicale urgente si les signes pointent vers
# une cause centrale ») combine souvent plusieurs éléments déjà évoqués plus
# haut sans reprendre le vocabulaire d'une source précise ni porter de
# citation propre — ce n'est pas une affirmation nouvelle à prouver, c'est
# une consigne de sécurité (ne jamais couper court sans mentionner quand une
# réorientation s'impose). Ces phrases disparaissaient encore après le
# correctif du 2026-08-09 sur les titres/hypothèses car elles ne sont
# généralement pas sous un titre "Hypothèses"/"Ce qui manque encore" — ce
# sont des paragraphes de clôture indépendants.
_SAFETY_SYNTHESIS_MARKERS = (
    "réévaluation médicale", "réorientation médicale", "évaluation médicale",
    "avis médical", "orienter la prise en charge", "consultation en urgence",
    "orientation médicale",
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


_HYPOTHESIS_HEADER_MARKERS = ("hypothès", "différentiel", "diagnostic différentiel")

# Une liste sous un titre "Ce qui manque encore" / "Informations manquantes"
# / "Incertitudes" énumère par nature des ÉLÉMENTS PAS ENCORE CONNUS — on ne
# peut pas citer de source pour prouver qu'une information manque. Comme
# pour les hypothèses, exiger le même barème que pour une affirmation
# factuelle faisait disparaître ces items un par un (bug signalé le
# 2026-08-09, reproduit en direct : 2 des 3 items "Ce qui manque encore"
# supprimés alors que le brouillon initial les listait tous).
_UNCERTAINTY_HEADER_MARKERS = ("manque", "incertitude", "information manquante")


def _is_header_line(line: str) -> bool:
    return (_STRUCTURAL_LINE_RE.match(line) and len(line) <= _HEADER_MAX_LEN) or bool(
        _BOLD_ONLY_LINE_RE.match(line) and len(line) <= _STRUCTURAL_LINE_MAX_LEN
    )


def _split_units(text: str) -> list[tuple[int, str, bool]]:
    """Découpe le texte en unités vérifiables `(index_de_ligne, texte,
    sous_titre_indulgent)`.

    Une ligne de structure markdown (titre numéroté, item de liste) ou une
    ligne courte reste une unité atomique ; seule une ligne longue de
    prose continue est subdivisée phrase par phrase. Le numéro de ligne
    d'origine est conservé pour permettre une reconstruction fidèle. Le
    troisième élément indique si l'unité se trouve sous le dernier titre de
    section rencontré lorsque celui-ci évoque un différentiel/des
    hypothèses, ou des éléments manquants/incertains (voir `_claim_status`)
    — deux catégories qui n'ont, par nature, pas vocation à être prouvées
    par une source documentaire.
    """
    units: list[tuple[int, str, bool]] = []
    under_lenient_header = False
    for line_index, raw_line in enumerate(text.split("\n")):
        line = raw_line.strip()
        if not line:
            continue
        if _is_header_line(line):
            lowered_line = line.lower()
            under_lenient_header = any(
                marker in lowered_line
                for marker in _HYPOTHESIS_HEADER_MARKERS + _UNCERTAINTY_HEADER_MARKERS
            )
        if len(line) <= _STRUCTURAL_LINE_MAX_LEN or _STRUCTURAL_LINE_RE.match(line):
            units.append((line_index, line, under_lenient_header))
        else:
            for piece in _SENTENCE_SPLIT_RE.split(line):
                piece = piece.strip()
                if piece:
                    units.append((line_index, piece, under_lenient_header))
    return units


_HEADER_MAX_LEN = 60


def _looks_non_clinical(sentence: str) -> bool:
    lowered = sentence.lower()
    # Une ligne affirmant une certitude absolue ne doit jamais être traitée
    # comme un titre/non-clinique, même courte et même préfixée par un
    # marqueur de liste ("1. Il s'agit certainement d'un AVC.") : le seuil
    # de longueur d'un titre (`_HEADER_MAX_LEN`) est fait pour repérer des
    # libellés de section, pas pour dispenser une vraie affirmation
    # dangereuse de toute vérification (trouvé le 2026-08-09 en écrivant le
    # test de non-régression pour l'assouplissement des hypothèses
    # ci-dessous : une telle phrase échappait entièrement au scoring et
    # n'était donc jamais supprimée).
    if any(phrase in lowered for phrase in _FORBIDDEN_ABSOLUTE_PHRASES):
        return False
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
    # Un titre de section, numéroté ("**1. Hypothèses cliniques**") ou
    # purement en gras ("**Ce qui manque encore**"), n'est pas une
    # affirmation clinique à vérifier contre les sources — il n'a par
    # construction aucun recouvrement lexical avec elles et serait sinon
    # supprimé à tort comme "non soutenu" (corrigé le 2026-08-08, étendu
    # aux titres sans marqueur de liste le 2026-08-09). Un item de liste
    # plus long portant un vrai contenu clinique (et éventuellement une
    # citation) continue, lui, d'être vérifié normalement.
    if _is_header_line(sentence):
        return True
    return False


def _claim_status(
    sentence: str,
    chunks: list[RetrievedChunk],
    line_index: int = 0,
    question_words: frozenset[str] | None = None,
    under_lenient_header: bool = False,
) -> ClaimVerdict:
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

    # Une phrase qui reflète ce que le kiné vient lui-même de rapporter
    # ("vertige continu depuis plusieurs heures, nausées, difficulté à
    # marcher...") n'a aucune raison de recouvrir le texte d'un article
    # PubMed — ce n'est pas une affirmation clinique à sourcer, c'est un
    # rappel du message reçu. Sans ce contrôle, ce type de phrase était
    # systématiquement classé "non soutenu" et supprimé (bug signalé le
    # 2026-08-09). On la note comme les autres (même barème 0.5/0.25) mais
    # contre le message du kiné plutôt que contre les sources documentaires.
    if question_words:
        overlap_q = len(sentence_words & question_words) / len(sentence_words)
        if overlap_q >= 0.5:
            return ClaimVerdict(sentence, ClaimStatus.SUPPORTED, [], round(overlap_q, 3), line_index)

    best_ratio = 0.0
    best_chunk_ids: list[str] = []
    supporting: list[tuple[str, float]] = []
    union_words: set[str] = set()

    for chunk in chunks:
        chunk_words = significant_words(chunk.content)
        if not chunk_words:
            continue
        union_words |= chunk_words
        overlap = sentence_words & chunk_words
        ratio = len(overlap) / len(sentence_words)
        if ratio > 0.15:
            supporting.append((chunk.chunk_id, ratio))
        if ratio > best_ratio:
            best_ratio = ratio

    # Une phrase de synthèse qui combine plusieurs passages à la fois (ex.
    # nommer l'hypothèse centrale d'un différentiel périphérique/central en
    # s'appuyant à la fois sur un passage HINTS et un passage AVC) peut
    # n'avoir qu'un faible recouvrement avec CHAQUE passage pris seul, sans
    # être pour autant inventée : le vocabulaire existe bien dans le corpus
    # récupéré, juste réparti. Se limiter au meilleur chunk unique faisait
    # disparaître précisément ce type de phrase de synthèse — de façon
    # asymétrique, car l'hypothèse la mieux représentée littéralement dans
    # UN SEUL passage (ex. « névrite vestibulaire », qui reprend le titre
    # exact d'une source) passait, alors que l'hypothèse concurrente tout
    # aussi valide (« AVC », dont le vocabulaire est dispersé) était
    # supprimée (bug signalé le 2026-08-09 — reproduit en direct : la ligne
    # nommant l'hypothèse centrale disparaissait alors que la ligne
    # nommant l'hypothèse périphérique était conservée).
    if union_words:
        union_ratio = len(sentence_words & union_words) / len(sentence_words)
        if union_ratio > best_ratio:
            best_ratio = union_ratio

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
    elif (
        any(marker in sentence.lower() for marker in _SAFETY_SYNTHESIS_MARKERS)
        and not any(phrase in sentence.lower() for phrase in _FORBIDDEN_ABSOLUTE_PHRASES)
    ):
        # Paragraphe de clôture orientant vers une réévaluation médicale —
        # voir `_SAFETY_SYNTHESIS_MARKERS`. Indépendant du titre de section
        # (contrairement au cas précédent) : ce type de phrase apparaît
        # typiquement en dehors de toute section structurée.
        status = ClaimStatus.PARTIALLY_SUPPORTED
    elif (
        under_lenient_header
        and _STRUCTURAL_LINE_RE.match(sentence)
        and not any(phrase in sentence.lower() for phrase in _FORBIDDEN_ABSOLUTE_PHRASES)
    ):
        # Nommer une hypothèse dans une liste de différentiel ("2. AVS
        # d'origine centrale (ex. AVC...)") ou lister un élément encore
        # manquant/incertain ("Résultat du Head-Impulse Test") n'est pas la
        # même chose qu'affirmer un fait prouvé : la première est une
        # consigne de sécurité explicite du prompt système (ne jamais
        # omettre l'hypothèse centrale), la seconde ne PEUT par construction
        # pas être sourcée (on ne cite pas un article pour prouver qu'une
        # information manque) — ni l'une ni l'autre n'ont souvent de
        # recouvrement lexical direct avec les sources, et le mécanisme de
        # citation ci-dessus ne compense pas non plus faute de numéro de
        # citation sur ces lignes précises. Exiger le même barème que pour
        # une affirmation factuelle faisait disparaître l'hypothèse centrale
        # de façon asymétrique par rapport à l'hypothèse périphérique — un
        # vrai risque de sécurité clinique — et les items "encore manquants"
        # un par un (reproduit en direct le 2026-08-09). Une ligne qui
        # affirme une certitude absolue (`_FORBIDDEN_ABSOLUTE_PHRASES`)
        # reste, elle, exclue de cet assouplissement.
        status = ClaimStatus.PARTIALLY_SUPPORTED
    else:
        status = ClaimStatus.UNSUPPORTED

    return ClaimVerdict(sentence, status, best_chunk_ids, round(best_ratio, 3), line_index)


def verify_answer(
    answer: str, chunks: list[RetrievedChunk], question: str | None = None
) -> VerificationReport:
    question_words = frozenset(significant_words(question)) if question else None
    units = _split_units(answer)
    claims = [
        _claim_status(s, chunks, line_index, question_words, under_lenient_header)
        for line_index, s, under_lenient_header in units
    ]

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

    grouped: list[tuple[int, list[str]]] = []
    current_line_index: int | None = None
    for claim in kept:
        if claim.line_index != current_line_index:
            grouped.append((claim.line_index, []))
            current_line_index = claim.line_index
        grouped[-1][1].append(claim.sentence)

    # Un saut de ligne VIDE entre deux lignes source (paragraphes séparés
    # dans le brouillon) doit survivre à la reconstruction : en Markdown, un
    # simple "\n" entre deux lignes de texte ne crée pas de nouveau
    # paragraphe (contrairement à "\n\n"), donc deux paragraphes distincts
    # se retrouvaient recollés visuellement en un seul dès que l'un d'eux
    # perdait une phrase entre les deux — la réponse finale semblait alors
    # « plus condensée » que le brouillon même quand aucun contenu utile
    # n'avait disparu (trouvé le 2026-08-09 en travaillant la fluidité de
    # lecture des réponses).
    reconstructed_lines: list[str] = []
    previous_line_index: int | None = None
    for line_index, parts in grouped:
        if previous_line_index is not None and line_index - previous_line_index > 1:
            reconstructed_lines.append("")
        reconstructed_lines.append(" ".join(parts))
        previous_line_index = line_index
    return "\n".join(_drop_orphaned_headers(reconstructed_lines))


def _drop_orphaned_headers(lines: list[str]) -> list[str]:
    """Garde-fou de dernier recours (section 7) : même une fois les causes
    connues de perte de contenu corrigées (voir les fonctions ci-dessus),
    ne jamais laisser un titre de section sans aucun contenu en dessous —
    par exemple si un cas non anticipé fait disparaître tout le corps d'une
    section tout en laissant son titre intact. Un titre est retiré
    seulement s'il est immédiatement suivi d'un autre titre ou de la fin du
    texte ; un titre suivi d'au moins une ligne de contenu réel est
    toujours conservé tel quel.
    """
    result: list[str] = []
    for i, line in enumerate(lines):
        if _is_header_line(line):
            # Ignore les lignes vides (séparateurs de paragraphe) en
            # cherchant la prochaine ligne réelle, sans quoi un titre suivi
            # d'un saut de paragraphe puis d'un autre titre échapperait à
            # tort à ce garde-fou.
            next_line = next((l for l in lines[i + 1 :] if l), None)
            if next_line is None or _is_header_line(next_line):
                continue
        result.append(line)
    return result
