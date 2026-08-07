"""Fournisseur basé sur l'API Google Gemini (nécessite GEMINI_API_KEY).

Conservé comme alternative disponible via `LLM_PROVIDER=gemini` ; Groq
(`app.llm.groq_provider`) est le fournisseur principal de KinéAssist.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from app.llm.base import LLMProvider
from app.llm.models import LLMRequest, LLMResponse
from app.sources.http_client import new_http_client


class GeminiLLMProvider(LLMProvider):
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model
        self._client = new_http_client(self.BASE_URL, timeout=60.0)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        payload = {
            "system_instruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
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

    async def generate(self, request: LLMRequest) -> LLMResponse:
        chunks = [chunk async for chunk in self.stream(request)]
        return LLMResponse(content="".join(chunks))
