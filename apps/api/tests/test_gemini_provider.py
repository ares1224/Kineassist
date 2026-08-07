import json

import httpx
import pytest

from app.rag.llm_provider import GeminiLLMProvider


def _sse_body(chunks: list[str]) -> bytes:
    lines = []
    for chunk in chunks:
        payload = {"candidates": [{"content": {"parts": [{"text": chunk}]}}]}
        lines.append(f"data: {json.dumps(payload)}\n\n")
    return "".join(lines).encode("utf-8")


@pytest.fixture
def provider(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert "key=fake-key" in str(request.url)
        assert request.url.path.endswith(":streamGenerateContent")
        return httpx.Response(
            200,
            content=_sse_body(["Bonjour", " le kiné", " [1]."]),
            headers={"content-type": "text/event-stream"},
        )

    p = GeminiLLMProvider(api_key="fake-key", model="gemini-2.0-flash")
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
async def test_error_status_raises_runtime_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, content=b'{"error": "invalid key"}')

    p = GeminiLLMProvider(api_key="bad-key", model="gemini-2.0-flash")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="403"):
        async for _ in p.stream("system", "user"):
            pass
