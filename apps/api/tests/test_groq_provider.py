import json

import httpx
import pytest

from app.rag.llm_provider import GroqLLMProvider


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


@pytest.mark.asyncio
async def test_stream_yields_text_chunks_in_order(provider):
    chunks = [c async for c in provider.stream("system", "user")]
    assert chunks == ["Bonjour", " le kiné", " [1]."]


@pytest.mark.asyncio
async def test_complete_joins_all_chunks(provider):
    result = await provider.complete("system", "user")
    assert result == "Bonjour le kiné [1]."


@pytest.mark.asyncio
async def test_done_marker_does_not_produce_a_chunk(provider):
    chunks = [c async for c in provider.stream("system", "user")]
    assert "[DONE]" not in chunks


@pytest.mark.asyncio
async def test_error_status_raises_runtime_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, content=b'{"error": "invalid api key"}')

    p = GroqLLMProvider(api_key="bad-key", model="llama-3.3-70b-versatile")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="401"):
        async for _ in p.stream("system", "user"):
            pass
