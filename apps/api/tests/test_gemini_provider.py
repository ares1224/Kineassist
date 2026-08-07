import json

import httpx
import pytest

from app.llm.gemini_provider import GeminiLLMProvider
from app.llm.models import LLMRequest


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
    request = LLMRequest(system_prompt="system", user_prompt="user")
    chunks = [c async for c in provider.stream(request)]
    assert chunks == ["Bonjour", " le kiné", " [1]."]


@pytest.mark.asyncio
async def test_generate_joins_all_chunks(provider):
    request = LLMRequest(system_prompt="system", user_prompt="user")
    response = await provider.generate(request)
    assert response.content == "Bonjour le kiné [1]."


@pytest.mark.asyncio
async def test_error_status_raises_runtime_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, content=b'{"error": "invalid key"}')

    p = GeminiLLMProvider(api_key="bad-key", model="gemini-2.0-flash")
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))

    request = LLMRequest(system_prompt="system", user_prompt="user")
    with pytest.raises(RuntimeError, match="403"):
        async for _ in p.stream(request):
            pass
