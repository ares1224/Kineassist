"""Abstraction du fournisseur LLM (section 5) — permet de changer de
fournisseur/modèle sans modifier le pipeline de génération.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.config import get_settings
from app.sources.http_client import new_http_client

settings = get_settings()

_FIRST_PASSAGE_RE = re.compile(r"^\[1\][^\n]*\n(.+?)(?:\n\n|\Z)", re.MULTILINE | re.DOTALL)


def _extract_first_passage_excerpt(user_prompt: str) -> str | None:
    """Récupère le corps du passage [1] dans le prompt utilisateur.

    Utilisé uniquement par `MockLLMProvider` pour produire une réponse dont
    le texte recoupe réellement les passages fournis — sans quoi la passe
    de vérification (`app.rag.verification`) rejetterait à raison le texte
    générique du mock comme non soutenu, et le pipeline aboutirait toujours
    à une abstention même quand la récupération a fonctionné.
    """
    match = _FIRST_PASSAGE_RE.search(user_prompt)
    if not match:
        return None
    excerpt = match.group(1).strip()
    return excerpt[:300]


class LLMProvider(ABC):
    @abstractmethod
    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]: ...

    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class MockLLMProvider(LLMProvider):
    """Générateur déterministe sans appel réseau, clairement identifié comme mock.

    Il ne fait *pas* de raisonnement clinique réel : il restitue une réponse
    structurée à partir des passages fournis dans `user_prompt`, ce qui
    permet de tester tout le pipeline (citations, abstention, vérification)
    sans dépendre d'une clé API. À remplacer par `AnthropicLLMProvider` (ou
    un autre fournisseur) en production.
    """

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        text = await self.complete(system_prompt, user_prompt)
        for i in range(0, len(text), 24):
            yield text[i : i + 24]

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "AUCUN PASSAGE PERTINENT" in user_prompt:
            return (
                "Je ne dispose pas de suffisamment d'éléments fiables dans la base "
                "documentaire pour soutenir une conclusion sur ce point précis. Je peux "
                "vous aider à préciser la situation clinique ou à identifier les "
                "informations manquantes."
            )

        excerpt = _extract_first_passage_excerpt(user_prompt)
        if not excerpt:
            return (
                "Je ne dispose pas de suffisamment d'éléments fiables dans la base "
                "documentaire pour soutenir une conclusion sur ce point précis. Je peux "
                "vous aider à préciser la situation clinique ou à identifier les "
                "informations manquantes."
            )

        return (
            f"Les éléments décrits peuvent être compatibles avec ce qu'indique la source "
            f"citée : « {excerpt} » [1]. Cette hypothèse reste à confronter à votre examen "
            f"clinique.\n\n(Réponse en mode mock, sans appel à un modèle de langage réel : "
            f"le texte ci-dessus restitue le passage documentaire le plus pertinent pour "
            f"valider le pipeline de bout en bout — récupération, citation, vérification. "
            f"Configurez LLM_PROVIDER=anthropic et une clé API pour un raisonnement clinique "
            f"réel fondé sur les sources récupérées.)"
        )


class AnthropicLLMProvider(LLMProvider):
    """Fournisseur réel basé sur l'API Anthropic (nécessite ANTHROPIC_API_KEY)."""

    def __init__(self, api_key: str, model: str):
        import anthropic

        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=1500,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=1500,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return "".join(block.text for block in response.content if block.type == "text")


class GeminiLLMProvider(LLMProvider):
    """Fournisseur réel basé sur l'API Google Gemini (nécessite GEMINI_API_KEY).

    Alternative à Anthropic ne nécessitant pas de moyen de paiement pour son
    palier gratuit au moment de l'écriture (aistudio.google.com, compte
    Google suffisant) — à revérifier à l'inscription, les conditions d'un
    fournisseur tiers peuvent changer sans préavis.
    """

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model
        self._client = new_http_client(self.BASE_URL, timeout=60.0)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        async with self._client.stream(
            "POST",
            f"/models/{self._model}:streamGenerateContent",
            params={"alt": "sse", "key": self._api_key},
            json=payload,
        ) as response:
            if response.status_code >= 400:
                body = await response.aread()
                raise RuntimeError(f"Gemini a répondu {response.status_code} : {body[:300]!r}")
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line.removeprefix("data:").strip()
                if not raw:
                    continue
                data = json.loads(raw)
                for candidate in data.get("candidates", []):
                    for part in candidate.get("content", {}).get("parts", []):
                        text = part.get("text")
                        if text:
                            yield text

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        chunks = [chunk async for chunk in self.stream(system_prompt, user_prompt)]
        return "".join(chunks)


class GroqLLMProvider(LLMProvider):
    """Fournisseur réel basé sur l'API Groq (nécessite GROQ_API_KEY).

    API compatible OpenAI (chat completions). Sert des modèles open-weight
    (Llama, etc.) plutôt qu'un modèle propriétaire — inscription par e-mail
    sur console.groq.com, sans association à un projet Google Cloud ni
    moyen de paiement pour son palier gratuit au moment de l'écriture (à
    revérifier à l'inscription, les conditions d'un fournisseur tiers
    peuvent changer sans préavis).
    """

    BASE_URL = "https://api.groq.com/openai/v1"

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model
        self._client = new_http_client(self.BASE_URL, timeout=60.0)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": True,
        }
        async with self._client.stream(
            "POST",
            "/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=payload,
        ) as response:
            if response.status_code >= 400:
                body = await response.aread()
                raise RuntimeError(f"Groq a répondu {response.status_code} : {body[:300]!r}")
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line.removeprefix("data:").strip()
                if not raw or raw == "[DONE]":
                    continue
                data = json.loads(raw)
                for choice in data.get("choices", []):
                    text = choice.get("delta", {}).get("content")
                    if text:
                        yield text

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        chunks = [chunk async for chunk in self.stream(system_prompt, user_prompt)]
        return "".join(chunks)


def get_llm_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY manquant alors que LLM_PROVIDER=anthropic")
        return AnthropicLLMProvider(settings.anthropic_api_key, settings.llm_model)
    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY manquant alors que LLM_PROVIDER=gemini")
        return GeminiLLMProvider(settings.gemini_api_key, settings.llm_model)
    if settings.llm_provider == "groq":
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY manquant alors que LLM_PROVIDER=groq")
        return GroqLLMProvider(settings.groq_api_key, settings.llm_model)
    raise NotImplementedError(f"Fournisseur LLM '{settings.llm_provider}' non implémenté.")
