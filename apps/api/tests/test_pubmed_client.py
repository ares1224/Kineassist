import httpx
import pytest

from app.sources.pubmed.client import PubMedClient
from app.sources.pubmed.normalize import parse_pubmed_article_set

_ESEARCH_JSON = {"esearchresult": {"idlist": ["11111111", "22222222"]}}

_EFETCH_XML = b"""<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>11111111</PMID>
      <Article>
        <Journal>
          <Title>Journal of Orthopaedic Research</Title>
          <JournalIssue><PubDate><Year>2024</Year><Month>Mar</Month><Day>15</Day></PubDate></JournalIssue>
        </Journal>
        <ArticleTitle>Effectiveness of active rehabilitation in rotator cuff tendinopathy</ArticleTitle>
        <Abstract><AbstractText>Randomized trial of early active rehabilitation.</AbstractText></Abstract>
        <AuthorList>
          <Author><LastName>Smith</LastName><ForeName>John</ForeName></Author>
          <Author><LastName>Dupont</LastName><ForeName>Marie</ForeName></Author>
        </AuthorList>
        <Language>eng</Language>
        <PublicationTypeList>
          <PublicationType>Journal Article</PublicationType>
          <PublicationType>Randomized Controlled Trial</PublicationType>
        </PublicationTypeList>
        <ELocationID EIdType="doi">10.1000/jor.2024.001</ELocationID>
      </Article>
      <MeshHeadingList>
        <MeshHeading><DescriptorName>Rotator Cuff Injuries</DescriptorName></MeshHeading>
      </MeshHeadingList>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1000/jor.2024.001</ArticleId>
        <ArticleId IdType="pmc">PMC1234567</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>22222222</PMID>
      <Article>
        <Journal>
          <Title>Some Journal</Title>
          <JournalIssue><PubDate><Year>2019</Year></PubDate></JournalIssue>
        </Journal>
        <ArticleTitle>Retracted study on a discredited technique</ArticleTitle>
        <PublicationTypeList>
          <PublicationType>Journal Article</PublicationType>
          <PublicationType>Retracted Publication</PublicationType>
        </PublicationTypeList>
      </Article>
      <CommentsCorrectionsList>
        <CommentsCorrections RefType="RetractionIn">
          <PMID>99999999</PMID>
        </CommentsCorrections>
      </CommentsCorrectionsList>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if "esearch.fcgi" in str(request.url):
            return httpx.Response(200, json=_ESEARCH_JSON)
        if "efetch.fcgi" in str(request.url):
            return httpx.Response(200, content=_EFETCH_XML)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


@pytest.fixture
def pubmed_client():
    http_client = httpx.AsyncClient(
        base_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils", transport=_mock_transport()
    )
    return PubMedClient(http_client=http_client)


@pytest.mark.asyncio
async def test_search_returns_pmids(pubmed_client):
    pmids = await pubmed_client.search("rotator cuff tendinopathy rehabilitation")
    assert pmids == ["11111111", "22222222"]


@pytest.mark.asyncio
async def test_fetch_articles_normalizes_metadata(pubmed_client):
    articles = await pubmed_client.fetch_articles(["11111111"])
    assert len(articles) == 1
    article = articles[0]
    assert article.title.startswith("Effectiveness of active rehabilitation")
    assert article.doi == "10.1000/jor.2024.001"
    assert article.journal == "Journal of Orthopaedic Research"
    assert article.publication_year == 2024
    assert "John Smith" in article.authors
    assert article.is_randomized_controlled_trial
    assert not article.is_retracted
    assert article.full_text_available is True


@pytest.mark.asyncio
async def test_fetch_articles_detects_retraction(pubmed_client):
    articles = await pubmed_client.fetch_articles(["22222222"])
    assert len(articles) == 1
    assert articles[0].is_retracted is True
    assert articles[0].retraction_pmid == "99999999"


@pytest.mark.asyncio
async def test_search_and_fetch_end_to_end(pubmed_client):
    articles = await pubmed_client.search_and_fetch("shoulder pain")
    assert len(articles) == 2
    assert {a.pmid for a in articles} == {"11111111", "22222222"}


@pytest.mark.asyncio
async def test_cache_avoids_second_network_call():
    call_count = {"efetch": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "efetch.fcgi" in str(request.url):
            call_count["efetch"] += 1
            return httpx.Response(200, content=_EFETCH_XML)
        return httpx.Response(404)

    http_client = httpx.AsyncClient(
        base_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        transport=httpx.MockTransport(handler),
    )
    client = PubMedClient(http_client=http_client)

    await client.fetch_articles(["11111111"])
    await client.fetch_articles(["11111111"])
    assert call_count["efetch"] == 1


def test_parse_empty_article_set_returns_empty_list():
    empty_xml = b'<?xml version="1.0"?><PubmedArticleSet></PubmedArticleSet>'
    assert parse_pubmed_article_set(empty_xml) == []
