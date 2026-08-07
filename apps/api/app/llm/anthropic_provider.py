"""Fournisseur basé sur l'API Anthropic (nécessite ANTHROPIC_API_KEY).

Conservé comme alternative disponible via `LLM_PROVIDER=anthropic` ; Groq
(`app.llm.groq_provider`) est le fournisseur principal de KinéAssist.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.llm.base import LLMProvider
from app.llm.models import LLMRequest, LLMResponse


class AnthropicLLMProvider(LLMProvider):
    def __init__(self, api_key: str, model: str):
        import anthropic

        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=1500,
            system=request.system_prompt,
            messages=[{"role": "user", "content": request.user_prompt}],
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def generate(self, request: LLMRequest) -> LLMResponse:
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=1500,
            system=request.system_prompt,
            messages=[{"role": "user", "content": request.user_prompt}],
        )
        content = "".join(block.text for block in response.content if block.type == "text")
        return LLMResponse(content=content)
