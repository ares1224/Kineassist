import httpx
import pytest

from app.sources.europe_pmc.client import EuropePmcClient
from app.sources.europe_pmc.normalize import parse_search_response

_SEARCH_RESPONSE_PAGE_1 = {
    "hitCount": 2,
    "nextCursorMark": "AoIIP...page2",
    "resultList": {
        "result": [
            {
                "id": "33666347",
                "source": "MED",
                "pmid": "33666347",
                "pmcid": "PMC7961510",
                "doi": "10.1002/msc.1538",
                "title": "Effects of exercise on knee osteoarthritis: A systematic review",
                "authorString": "Smith J, Dupont M.",
                "journalInfo": {"journal": {"title": "Musculoskeletal care"}},
                "pubYear": "2021",
                "abstractText": "Knee osteoarthritis is the most common joint disease.",
                "pubTypeList": {"pubType": ["Journal Article", "Review", "Systematic Review"]},
                "meshHeadingList": {"meshHeading": [{"descriptorName": "Osteoarthritis, Knee"}]},
                "isOpenAccess": "Y",
                "license": "cc by",
                "fullTextUrlList": {
                    "fullTextUrl": [
                        {
                            "availability": "Open access",
                            "documentStyle": "html",
                            "url": "https://europepmc.org/articles/PMC7961510",
                            "site": "Europe_PMC",
                        }
                    ]
                },
            }
        ]
    },
}

_SEARCH_RESPONSE_PAGE_2 = {
    "hitCount": 2,
    "nextCursorMark": "AoIIP...page2",
    "resultList": {
        "result": [
            {
                "id": "34932514",
                "source": "MED",
                "pmid": "34932514",
                "title": "ACL Reconstruction Recovery and Rehabilitation: A Systematic Review",
                "authorString": "Lee K.",
                "journalTitle": "The Journal of bone and joint surgery",
                "pubYear": "2022",
                "abstractText": "The success of ACL reconstruction is influenced by rehabilitation.",
                "pubTypeList": {"pubType": ["Journal Article"]},
                "isOpenAccess": "N",
            }
        ]
    },
}


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        cursor = request.url.params.get("cursorMark")
        if cursor == "*":
            return httpx.Response(200, json=_SEARCH_RESPONSE_PAGE_1)
        if cursor == "AoIIP...page2":
            return httpx.Response(200, json=_SEARCH_RESPONSE_PAGE_2)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


@pytest.fixture
def europe_pmc_client():
    http_client = httpx.AsyncClient(
        base_url="https://www.ebi.ac.uk/europepmc/webservices/rest", transport=_mock_transport()
    )
    return EuropePmcClient(http_client=http_client)


@pytest.mark.asyncio
async def test_search_normalizes_metadata(europe_pmc_client):
    articles, next_cursor, hit_count = await europe_pmc_client.search("knee osteoarthritis exercise")
    assert hit_count == 2
    assert len(articles) == 1
    article = articles[0]
    assert article.title.startswith("Effects of exercise on knee osteoarthritis")
    assert article.pmid == "33666347"
    assert article.pmcid == "PMC7961510"
    assert article.doi == "10.1002/msc.1538"
    assert article.journal == "Musculoskeletal care"
    assert article.publication_year == 2021
    assert "Smith J" in article.authors
    assert article.is_open_access is True
    assert article.licence == "cc by"
    assert article.full_text_url == "https://europepmc.org/articles/PMC7961510"
    assert article.is_review_or_meta_analysis is True
    assert next_cursor == "AoIIP...page2"


@pytest.mark.asyncio
async def test_search_falls_back_to_journal_title_field(europe_pmc_client):
    articles, _next_cursor, _hit_count = await europe_pmc_client.search(
        "acl reconstruction", cursor_mark="AoIIP...page2"
    )
    assert articles[0].journal == "The Journal of bone and joint surgery"
    assert articles[0].is_open_access is False
    assert articles[0].full_text_url is None


@pytest.mark.asyncio
async def test_search_and_fetch_paginates_across_cursor(europe_pmc_client):
    articles = await europe_pmc_client.search_and_fetch("osteoarthritis OR acl", max_results=2)
    assert {a.source_id for a in articles} == {"33666347", "34932514"}


@pytest.mark.asyncio
async def test_search_and_fetch_stops_at_max_results(europe_pmc_client):
    articles = await europe_pmc_client.search_and_fetch("osteoarthritis OR acl", max_results=1)
    assert len(articles) == 1


def test_parse_search_response_missing_result_list_returns_empty():
    articles, next_cursor, hit_count = parse_search_response({})
    assert articles == []
    assert next_cursor is None
    assert hit_count == 0


def test_parse_search_response_skips_entries_without_title():
    payload = {"resultList": {"result": [{"id": "1"}]}}
    articles, _next_cursor, _hit_count = parse_search_response(payload)
    assert articles == []
