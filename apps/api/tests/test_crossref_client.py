import httpx
import pytest

from app.sources.crossref.client import CrossrefClient

_WORK_JSON = {
    "status": "ok",
    "message": {
        "DOI": "10.1016/j.physio.2011.08.002",
        "title": ["Exercise for rotator cuff tendinopathy: a systematic review"],
        "author": [{"given": "Chris", "family": "Littlewood"}],
        "container-title": ["Physiotherapy"],
        "publisher": "Elsevier BV",
        "published": {"date-parts": [[2012, 6]]},
        "type": "journal-article",
        "URL": "https://doi.org/10.1016/j.physio.2011.08.002",
        "member": "78",
    },
}

_RETRACTED_WORK_JSON = {
    "status": "ok",
    "message": {
        "DOI": "10.1000/retracted-example",
        "title": ["A study later retracted"],
        "update-to": [{"type": "retraction", "label": "Retraction"}],
    },
}


def _handler(request: httpx.Request) -> httpx.Response:
    if "/works/10.1016" in str(request.url):
        return httpx.Response(200, json=_WORK_JSON)
    if "/works/10.1000/retracted-example" in str(request.url):
        return httpx.Response(200, json=_RETRACTED_WORK_JSON)
    if "/works/" in str(request.url):
        return httpx.Response(404)
    return httpx.Response(500)


@pytest.fixture
def crossref_client():
    http_client = httpx.AsyncClient(
        base_url="https://api.crossref.org", transport=httpx.MockTransport(_handler)
    )
    return CrossrefClient(http_client=http_client)


@pytest.mark.asyncio
async def test_verify_doi_returns_normalized_metadata(crossref_client):
    work = await crossref_client.verify_doi("10.1016/j.physio.2011.08.002")
    assert work is not None
    assert work.title == "Exercise for rotator cuff tendinopathy: a systematic review"
    assert work.container_title == "Physiotherapy"
    assert work.published_year == 2012
    assert "Chris Littlewood" in work.authors
    assert work.is_retracted is False


@pytest.mark.asyncio
async def test_verify_doi_returns_none_for_unknown_doi(crossref_client):
    work = await crossref_client.verify_doi("10.9999/does-not-exist")
    assert work is None


@pytest.mark.asyncio
async def test_verify_doi_detects_retraction(crossref_client):
    work = await crossref_client.verify_doi("10.1000/retracted-example")
    assert work is not None
    assert work.is_retracted is True


@pytest.mark.asyncio
async def test_verify_doi_normalizes_url_prefix(crossref_client):
    work = await crossref_client.verify_doi("https://doi.org/10.1016/j.physio.2011.08.002")
    assert work is not None
    assert work.doi == "10.1016/j.physio.2011.08.002"
