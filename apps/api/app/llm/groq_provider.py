"""Fournisseur Groq (nécessite GROQ_API_KEY) — moteur conversationnel
principal de KinéAssist (voir la demande utilisateur du 2026-08-07).

Rôle strict de ce module : formuler une réponse en français à partir du
prompt système et des passages RAG déjà sélectionnés par
`app.rag.pipeline` — jamais une source de connaissance clinique en soi
(« NO SOURCE → NO CLINICAL CLAIM », appliqué en aval par
`app.rag.verification`, pas ici).

API compatible OpenAI (chat completions). Le modèle est entièrement
piloté par configuration (`settings.groq_model`) : jamais codé en dur, et
jamais substitué silencieusement par un autre modèle en cas d'erreur — une
erreur Groq (modèle inexistant, clé invalide...) est répercutée telle
quelle, en clair, au lieu d'être masquée.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from collections.abc import AsyncIterator

import httpx

from app.llm.base import LLMProvider
from app.llm.models import LLMRequest, LLMResponse
from app.sources.http_client import new_http_client

# 429 (rate limit) et 5xx transitoires seulement : jamais 4xx applicatifs
# (clé invalide, modèle inconnu, requête malformée) qui doivent remonter
# immédiatement et clairement plutôt que d'être masqués par une nouvelle
# tentative silencieuse.
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 3
_BASE_DELAY_SECONDS = 0.5

# Au-delà de cette attente, on abandonne plutôt que de bloquer la requête
# HTTP du kiné en silence : le bouton « Réessayer » existant (section 22)
# reste la bonne solution pour une limite de débit qui se lève dans
# plusieurs dizaines de secondes.
_MAX_RETRY_AFTER_SECONDS = 20.0

_RETRY_AFTER_BODY_RE = re.compile(r"try again in (\d+(?:\.\d+)?)s", re.IGNORECASE)
_DURATION_HEADER_RE = re.compile(r"(?:(\d+)m)?(\d+(?:\.\d+)?)s")


def _parse_duration_header(value: str) -> float | None:
    """Parse le format Groq `x-ratelimit-reset-tokens` (ex. "32.002s",
    "4m19.2s") ou un simple `Retry-After` en secondes.
    """
    try:
        return float(value)
    except ValueError:
        pass
    match = _DURATION_HEADER_RE.fullmatch(value.strip())
    if not match:
        return None
    minutes = float(match.group(1)) if match.group(1) else 0.0
    return minutes * 60 + float(match.group(2))


def _retry_after_seconds(response: httpx.Response, body: bytes) -> float | None:
    header = response.headers.get("retry-after")
    if header:
        parsed = _parse_duration_header(header)
        if parsed is not None:
            return parsed
    match = _RETRY_AFTER_BODY_RE.search(body.decode("utf-8", errors="replace"))
    if match:
        return float(match.group(1))
    return None


async def _backoff_sleep(attempt: int) -> None:
    """Backoff exponentiel + gigue — évite les tentatives synchronisées
    (« thundering herd ») en cas d'incident Groq affectant plusieurs
    conversations en même temps.
    """
    delay = _BASE_DELAY_SECONDS * (2 ** (attempt - 1)) + random.uniform(0, _BASE_DELAY_SECONDS)
    await asyncio.sleep(delay)


class GroqLLMProvider(LLMProvider):
    BASE_URL = "https://api.groq.com/openai/v1"

    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
        reasoning_effort: str | None = None,
    ):
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_completion_tokens = max_completion_tokens
        self._reasoning_effort = reasoning_effort
        self._client = new_http_client(self.BASE_URL, timeout=60.0)
        self.last_finish_reason: str | None = None

    def _payload(self, request: LLMRequest) -> dict:
        payload: dict = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "stream": True,
        }
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        if self._max_completion_tokens is not None:
            payload["max_completion_tokens"] = self._max_completion_tokens
        if self._reasoning_effort:
            # Uniquement pris en compte par les modèles qui le supportent
            # (ex. openai/gpt-oss-*) — Groq ignore le champ sinon.
            payload["reasoning_effort"] = self._reasoning_effort
        return payload

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        payload = self._payload(request)
        attempt = 0
        while True:
            attempt += 1
            try:
                async with self._client.stream(
                    "POST",
                    "/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        if response.status_code in _RETRYABLE_STATUS_CODES and attempt < _MAX_ATTEMPTS:
                            retry_after = (
                                _retry_after_seconds(response, body)
                                if response.status_code == 429
                                else None
                            )
                            if retry_after is not None and retry_after > _MAX_RETRY_AFTER_SECONDS:
                                raise RuntimeError(
                                    f"Groq limite de débit atteinte (modèle « {self._model} ») : "
                                    f"nouvelle tentative possible dans environ {retry_after:.0f}s — "
                                    "réessayez dans quelques instants."
                                )
                            if retry_after is not None:
                                await asyncio.sleep(retry_after + random.uniform(0, 0.5))
                            else:
                                await _backoff_sleep(attempt)
                            continue
                        raise RuntimeError(
                            f"Groq a répondu {response.status_code} (modèle « {self._model} ») : "
                            f"{body[:300]!r}"
                        )
                    # Une fois le flux ouvert avec un statut valide, on ne
                    # retente plus : une nouvelle tentative dupliquerait
                    # partiellement la réponse déjà émise au kiné. Une
                    # coupure à ce stade remonte comme une erreur normale —
                    # gérée par le message-level retry existant (section 22).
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
                            # Le dernier chunk du flux porte `finish_reason`
                            # (les autres l'ont à `null`) — "length" signale
                            # que `max_completion_tokens` a été atteint avant
                            # la fin naturelle de la réponse, jamais visible
                            # dans le texte lui-même (section 21/22 : une
                            # réponse tronquée en plein mot ne doit jamais
                            # être marquée "completed").
                            finish_reason = choice.get("finish_reason")
                            if finish_reason:
                                self.last_finish_reason = finish_reason
                    return
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                if attempt >= _MAX_ATTEMPTS:
                    raise RuntimeError(
                        f"Groq injoignable après {attempt} tentative(s) : {exc}"
                    ) from exc
                await _backoff_sleep(attempt)

    async def generate(self, request: LLMRequest) -> LLMResponse:
        chunks = [chunk async for chunk in self.stream(request)]
        return LLMResponse(content="".join(chunks))
