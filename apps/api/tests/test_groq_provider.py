import json

import httpx
import pytest

from app.llm.groq_provider import GroqLLMProvider
from app.llm.models import LLMRequest


def _sse_body(chunks: list[str]) -> bytes:
    lines = []
    for chunk in chunks:
        payload = {"choices": [{"delta": {"content": chunk}}]}
        lines.append(f"data: {json.dumps(payload)}\n\n")
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode("utf-8")


@pytest.fixture
def provider():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer fake-key"
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(
            200,
            content=_sse_body(["Bonjour", " le kiné", " [1]."]),
            headers={"content-type": "text/event-stream"},
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))
    return p


def _request() -> LLMRequest:
    return LLMRequest(system_prompt="system", user_prompt="user")


@pytest.mark.asyncio
async def test_stream_yields_text_chunks_in_order(provider):
    chunks = [c async for c in provider.stream(_request())]
    assert chunks == ["Bonjour", " le kiné", " [1]."]


@pytest.mark.asyncio
async def test_generate_joins_all_chunks(provider):
    response = await provider.generate(_request())
    assert response.content == "Bonjour le kiné [1]."


@pytest.mark.asyncio
async def test_done_marker_does_not_produce_a_chunk(provider):
    chunks = [c async for c in provider.stream(_request())]
    assert "[DONE]" not in chunks


@pytest.mark.asyncio
async def test_last_finish_reason_stays_none_on_normal_completion(provider):
    """Le champ `finish_reason` du dernier chunk Groq vaut "stop" en fin de
    réponse normale — ne doit jamais être interprété comme une troncature.
    """
    [c async for c in provider.stream(_request())]
    assert provider.last_finish_reason != "length"


@pytest.mark.asyncio
async def test_last_finish_reason_captures_length_on_truncation():
    """Reproduction du bug de troncature signalé le 2026-08-08/09 : quand
    `max_completion_tokens` est atteint avant la fin naturelle de la
    réponse, Groq renvoie `finish_reason: "length"` sur le dernier chunk —
    jamais visible dans le texte lui-même. Le fournisseur doit exposer
    cette information pour que l'appelant ne persiste jamais un tel
    brouillon comme "completed" (voir `app/routers/conversations.py`).
    """

    def handler(request: httpx.Request) -> httpx.Response:
        body = (
            f"data: {json.dumps({'choices': [{'delta': {'content': 'Réaliser le test de sk'}}]})}\n\n"
            f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'length'}]})}\n\n"
            "data: [DONE]\n\n"
        ).encode("utf-8")
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    assert p.last_finish_reason is None
    [c async for c in p.stream(_request())]
    assert p.last_finish_reason == "length"


@pytest.mark.asyncio
async def test_error_status_raises_runtime_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, content=b'{"error": "invalid api key"}')

    p = GroqLLMProvider(api_key="bad-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="401"):
        async for _ in p.stream(_request()):
            pass


@pytest.mark.asyncio
async def test_unavailable_model_error_names_the_model_not_swapped_silently():
    """Section 3 : une erreur de modèle doit être claire et ne jamais
    déclencher une bascule silencieuse vers un autre modèle.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, content=b'{"error": "model not found"}')

    p = GroqLLMProvider(api_key="fake-key", model="modele-inexistant")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="modele-inexistant"):
        async for _ in p.stream(_request()):
            pass


@pytest.mark.asyncio
async def test_payload_carries_temperature_max_tokens_and_reasoning_effort():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            content=_sse_body(["ok"]),
            headers={"content-type": "text/event-stream"},
        )

    p = GroqLLMProvider(
        api_key="fake-key",
        model="openai/gpt-oss-120b",
        temperature=0.2,
        max_completion_tokens=4000,
        reasoning_effort="high",
    )
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    async for _ in p.stream(_request()):
        pass

    assert captured["model"] == "openai/gpt-oss-120b"
    assert captured["temperature"] == 0.2
    assert captured["max_completion_tokens"] == 4000
    assert captured["reasoning_effort"] == "high"


@pytest.mark.asyncio
async def test_reasoning_effort_omitted_when_not_configured():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200, content=_sse_body(["ok"]), headers={"content-type": "text/event-stream"}
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    async for _ in p.stream(_request()):
        pass

    assert "reasoning_effort" not in captured
    assert "temperature" not in captured


@pytest.mark.asyncio
async def test_retries_on_retryable_status_then_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return httpx.Response(503, content=b"service unavailable")
        return httpx.Response(
            200,
            content=_sse_body(["Bonjour"]),
            headers={"content-type": "text/event-stream"},
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    chunks = [c async for c in p.stream(_request())]
    assert chunks == ["Bonjour"]
    assert attempts["count"] == 3


@pytest.mark.asyncio
async def test_gives_up_after_max_attempts_on_persistent_retryable_error():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(503, content=b"service unavailable")

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="503"):
        async for _ in p.stream(_request()):
            pass
    assert attempts["count"] == 3


@pytest.mark.asyncio
async def test_does_not_retry_on_non_retryable_client_error():
    """400/401/403/404/422 doivent remonter immédiatement — jamais retentés,
    jamais masqués par une bascule de modèle.
    """
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(401, content=b'{"error": "invalid api key"}')

    p = GroqLLMProvider(api_key="bad-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="401"):
        async for _ in p.stream(_request()):
            pass
    assert attempts["count"] == 1


@pytest.mark.asyncio
async def test_honors_short_retry_after_on_429_then_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 2:
            return httpx.Response(
                429,
                content=b'{"error": {"message": "Please try again in 0.2s."}}',
            )
        return httpx.Response(
            200, content=_sse_body(["Bonjour"]), headers={"content-type": "text/event-stream"}
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    chunks = [c async for c in p.stream(_request())]
    assert chunks == ["Bonjour"]
    assert attempts["count"] == 2


@pytest.mark.asyncio
async def test_gives_up_immediately_when_retry_after_too_long():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(
            429,
            content=b'{"error": {"message": "Please try again in 45.0s."}}',
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="45s"):
        async for _ in p.stream(_request()):
            pass
    # Une seule tentative : inutile de retenter quand l'attente annoncée
    # dépasse le seuil raisonnable pour une requête HTTP synchrone.
    assert attempts["count"] == 1


@pytest.mark.asyncio
async def test_retries_on_network_error_then_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise httpx.ConnectError("connection reset", request=request)
        return httpx.Response(
            200, content=_sse_body(["Bonjour"]), headers={"content-type": "text/event-stream"}
        )

    p = GroqLLMProvider(api_key="fake-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    chunks = [c async for c in p.stream(_request())]
    assert chunks == ["Bonjour"]
    assert attempts["count"] == 2
