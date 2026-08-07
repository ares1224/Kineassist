import httpx
import pytest

from app.rag.embeddings import VoyageEmbeddingProvider


def _handler(request: httpx.Request) -> httpx.Response:
    body = request.read()
    import json

    payload = json.loads(body)
    texts = payload["input"]
    assert payload["input_type"] in ("query", "document", None)
    return httpx.Response(
        200,
        json={
            "data": [
                # Renvoyés volontairement dans le désordre pour vérifier
                # que le fournisseur les retrie par "index".
                {"index": i, "embedding": [float(i)] * 4}
                for i in reversed(range(len(texts)))
            ]
        },
    )


@pytest.fixture
def provider(monkeypatch):
    p = VoyageEmbeddingProvider(api_key="fake-key", model="voyage-3-lite", dimension=4)
    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(_handler))
    return p


@pytest.mark.asyncio
async def test_embed_returns_vectors_in_request_order(provider):
    vectors = await provider.embed(["a", "b", "c"], input_type="document")
    assert vectors == [[0.0] * 4, [1.0] * 4, [2.0] * 4]


@pytest.mark.asyncio
async def test_embed_empty_list_returns_empty(provider):
    assert await provider.embed([]) == []


@pytest.mark.asyncio
async def test_embed_raises_on_error_status():
    p = VoyageEmbeddingProvider(api_key="bad-key", model="voyage-3-lite", dimension=4)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="unauthorized")

    p._client = httpx.AsyncClient(base_url=p.BASE_URL, transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match="401"):
        await p.embed(["a"])
