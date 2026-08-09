"""Orchestrateur du pipeline conversationnel (sections 4, 9-13).

Ordre obligatoire, non contournable :
anonymisation -> repérage des drapeaux rouges -> (si sûr) recherche hybride
-> génération fondée sur les sources -> vérification des affirmations
-> abstention si nécessaire.

Ce module ne fait aucune I/O réseau/DB lui-même à l'exception de l'appel
`hybrid_search` (DB) et `llm_provider` (réseau, ou mock) qui lui sont
injectés/appelés explicitement — cela permet de tester la logique de
décision (sûreté, abstention) indépendamment de la base de données.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider
from app.llm.models import LLMRequest
from app.pii.detector import AnonymizationResult, anonymize
from app.rag.fusion import RetrievedChunk, get_reranker, select_top_passages
from app.rag.prompt_builder import build_user_prompt
from app.rag.specialty import detect_specialty
from app.rag.system_prompt import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from app.rag.verification import (
    DocumentationLevel,
    VerificationReport,
    strip_unsupported_claims,
    verify_answer,
)
from app.safety.red_flags import CATEGORY_INFO, SafetyScreeningResult, screen_text


@dataclass
class SafetyResponse:
    content: str
    category_label: str
    urgency: str


def build_safety_response(screening: SafetyScreeningResult) -> SafetyResponse:
    top = screening.highest
    assert top is not None
    info = CATEGORY_INFO[top.category]
    urgency_line = (
        "**Vigilance : évaluation médicale immédiate recommandée.**"
        if info["urgency"] == "immediate"
        else "**Vigilance : avis médical à obtenir rapidement.**"
    )
    content = (
        f"{urgency_line}\n\n"
        f"Élément de vigilance identifié : {info['label']}.\n\n"
        f"{info['guidance']}\n\n"
        "Cette analyse ne remplace pas votre évaluation clinique : elle vous signale un "
        "point de vigilance à confronter à votre examen. Avant toute prise en charge "
        "kinésithérapique détaillée, une réorientation médicale est à envisager selon la "
        "situation clinique réelle observée."
    )
    return SafetyResponse(content=content, category_label=info["label"], urgency=info["urgency"])


ABSTENTION_MESSAGE = (
    "Je ne dispose pas de suffisamment d'éléments fiables dans la base documentaire pour "
    "soutenir une conclusion sur ce point. Je peux vous aider à préciser la situation "
    "clinique ou à identifier les informations manquantes."
)


@dataclass
class PreparedContext:
    cleaned_text: str
    anonymization: AnonymizationResult
    safety: SafetyScreeningResult
    specialty: str | None
    passages: list[RetrievedChunk]
    abstain: bool
    system_prompt: str = SYSTEM_PROMPT
    user_prompt: str | None = None


def prepare_context(
    raw_text: str,
    history: list[tuple[str, str]],
    candidates: list[RetrievedChunk],
) -> PreparedContext | None:
    """Étape déterministe (anonymisation + sécurité + sélection), sans DB ni LLM.

    Retourne `None` si le message doit être bloqué (risque élevé, section 4) :
    dans ce cas l'appelant ne doit rien envoyer au modèle ni stocker le texte brut.
    """
    anonymization = anonymize(raw_text)
    if anonymization.blocked:
        return None

    cleaned_text = anonymization.cleaned_text
    safety = screen_text(cleaned_text)
    specialty, _ = detect_specialty(cleaned_text)

    if safety.triggered:
        return PreparedContext(
            cleaned_text=cleaned_text,
            anonymization=anonymization,
            safety=safety,
            specialty=specialty,
            passages=[],
            abstain=False,
        )

    reranked = get_reranker().score(cleaned_text, candidates) if candidates else []
    selection = select_top_passages(reranked)
    user_prompt = None
    if not selection.abstain:
        user_prompt = build_user_prompt(history, cleaned_text, selection.selected)

    return PreparedContext(
        cleaned_text=cleaned_text,
        anonymization=anonymization,
        safety=safety,
        specialty=specialty,
        passages=selection.selected,
        abstain=selection.abstain,
        user_prompt=user_prompt,
    )


@dataclass
class FinalizedAnswer:
    content: str
    documentation_level: DocumentationLevel
    citations: list[dict] = field(default_factory=list)
    verification: VerificationReport | None = None


def finalize_answer(
    raw_answer: str, passages: list[RetrievedChunk], question: str | None = None
) -> FinalizedAnswer:
    if not raw_answer.strip():
        # Le fournisseur LLM a renvoyé un texte vide (ex. budget de
        # génération épuisé par le raisonnement interne d'un modèle de
        # raisonnement avant toute sortie visible) — ne jamais persister un
        # message assistant vide (section 32) : c'est précisément le bug
        # « réponse invisible » à éviter. On substitue le message
        # d'abstention plutôt que de laisser `content` vide.
        report = verify_answer("", passages, question)
        return FinalizedAnswer(
            content=ABSTENTION_MESSAGE,
            documentation_level=DocumentationLevel.INSUFFICIENT,
            citations=[],
            verification=report,
        )

    report = verify_answer(raw_answer, passages, question)
    content = raw_answer
    if (
        report.unsupported_count > 0
        or report.citation_missing_count > 0
        or report.has_forbidden_absolute_language
    ):
        content = strip_unsupported_claims(raw_answer, report)
        # Une seconde vérification sur le texte nettoyé affine le niveau affiché.
        report = verify_answer(content, passages, question)

    citations = [
        {
            "ref": i,
            "document_id": p.document_id,
            "chunk_id": p.chunk_id,
            "document_title": p.document_title,
            "organization": p.organization,
            "year": p.year,
            "section": p.section_title,
            "page": p.page_number,
            "excerpt": p.content[:400],
            "official_url": p.official_url,
        }
        for i, p in enumerate(passages, start=1)
        if f"[{i}]" in content
    ]

    return FinalizedAnswer(
        content=content, documentation_level=report.documentation_level, citations=citations,
        verification=report,
    )


async def generate_raw_answer(system_prompt: str, user_prompt: str, provider: LLMProvider | None = None) -> str:
    provider = provider or get_llm_provider()
    response = await provider.generate(LLMRequest(system_prompt=system_prompt, user_prompt=user_prompt))
    return response.content
