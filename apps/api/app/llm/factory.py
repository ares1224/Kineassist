"""Sélection du fournisseur LLM actif à partir de `settings.llm_provider`.

Point d'entrée unique utilisé par le pipeline (app/rag/pipeline.py,
app/routers/conversations.py) — ces modules ne connaissent que
`LLMProvider` (app/llm/base.py) et n'importent jamais un fournisseur
concret directement.
"""

from __future__ import annotations

from app.config import get_settings
from app.llm.base import LLMProvider


def get_llm_provider() -> LLMProvider:
    settings = get_settings()

    if settings.llm_provider == "mock":
        from app.llm.mock_provider import MockLLMProvider

        return MockLLMProvider()

    if settings.llm_provider == "groq":
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY manquant alors que LLM_PROVIDER=groq")
        from app.llm.groq_provider import GroqLLMProvider

        return GroqLLMProvider(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            temperature=settings.groq_temperature,
            max_completion_tokens=settings.groq_max_completion_tokens,
            reasoning_effort=settings.groq_reasoning_effort or None,
        )

    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY manquant alors que LLM_PROVIDER=anthropic")
        from app.llm.anthropic_provider import AnthropicLLMProvider

        return AnthropicLLMProvider(settings.anthropic_api_key, settings.llm_model)

    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY manquant alors que LLM_PROVIDER=gemini")
        from app.llm.gemini_provider import GeminiLLMProvider

        return GeminiLLMProvider(settings.gemini_api_key, settings.llm_model)

    raise NotImplementedError(f"Fournisseur LLM '{settings.llm_provider}' non implémenté.")
