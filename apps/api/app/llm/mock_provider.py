"""Générateur déterministe sans appel réseau (section 43) — jamais présenté
comme une analyse clinique réelle.

Il ne fait *pas* de raisonnement clinique réel : il restitue une réponse
structurée à partir des passages fournis dans `request.user_prompt`, ce qui
permet de tester tout le pipeline (citations, abstention, vérification)
sans dépendre d'une clé API. Sert de secours en développement/tests ;
`LLM_PROVIDER=groq` est le fournisseur réel en production.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from app.llm.base import LLMProvider
from app.llm.models import LLMRequest, LLMResponse

_FIRST_PASSAGE_RE = re.compile(r"^\[1\][^\n]*\n(.+?)(?:\n\n|\Z)", re.MULTILINE | re.DOTALL)

_MOCK_DISCLAIMER = (
    "\n\n(Mode démonstration — génération clinique réelle désactivée : ce texte restitue "
    "le passage documentaire le plus pertinent pour valider le pipeline de bout en bout "
    "— récupération, citation, vérification — sans appel à un modèle de langage réel. "
    "Configurez LLM_PROVIDER=groq et une clé API pour un raisonnement clinique réel fondé "
    "sur les sources récupérées.)"
)

_ABSTENTION_TEXT = (
    "Je ne dispose pas de suffisamment d'éléments fiables dans la base documentaire "
    "pour soutenir une conclusion sur ce point précis. Je peux vous aider à préciser la "
    "situation clinique ou à identifier les informations manquantes."
)


def _extract_first_passage_excerpt(user_prompt: str) -> str | None:
    """Récupère le corps du passage [1] dans le prompt utilisateur.

    Sans quoi la passe de vérification (`app.rag.verification`) rejetterait
    à raison le texte générique du mock comme non soutenu, et le pipeline
    aboutirait toujours à une abstention même quand la récupération a
    fonctionné.
    """
    match = _FIRST_PASSAGE_RE.search(user_prompt)
    if not match:
        return None
    excerpt = match.group(1).strip()
    return excerpt[:300]


class MockLLMProvider(LLMProvider):
    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        response = await self.generate(request)
        for i in range(0, len(response.content), 24):
            yield response.content[i : i + 24]

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if "AUCUN PASSAGE PERTINENT" in request.user_prompt:
            return LLMResponse(content=_ABSTENTION_TEXT)

        excerpt = _extract_first_passage_excerpt(request.user_prompt)
        if not excerpt:
            return LLMResponse(content=_ABSTENTION_TEXT)

        content = (
            f"Les éléments décrits peuvent être compatibles avec ce qu'indique la source "
            f"citée : « {excerpt} » [1]. Cette hypothèse reste à confronter à votre examen "
            f"clinique.{_MOCK_DISCLAIMER}"
        )
        return LLMResponse(content=content)
