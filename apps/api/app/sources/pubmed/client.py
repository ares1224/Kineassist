"""Client NCBI E-utilities pour PubMed (section 3 du cahier des charges).

Utilisé uniquement par le parcours d'acquisition documentaire côté
administrateur (`/admin/sources/discover`) — jamais pendant une conversation
clinique (section 15 : pas de recherche Web en direct dans le chat).

`http_client` est injectable pour les tests (voir
`tests/test_pubmed_client.py`, réponses HTTP simulées, aucun appel réseau
réel dans la suite de tests).
"""

from __future__ import annotations

import httpx

from app.config import get_settings
from app.sources.cache import TTLCache
from app.sources.http_client import new_http_client
from app.sources.pubmed.errors import PubMedError, PubMedRateLimitError
from app.sources.pubmed.models import PubMedArticle
from app.sources.pubmed.normalize import parse_pubmed_article_set
from app.sources.rate_limit import MinIntervalRateLimiter

settings = get_settings()

EUTILS_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL_NAME = "kineassist"


class PubMedClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        contact_email: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: TTLCache[PubMedArticle] | None = None,
    ):
        self._api_key = api_key
        self._contact_email = contact_email
        self._owns_client = http_client is None
        self._http_client = http_client or new_http_client(EUTILS_BASE_URL)
        self._cache = cache or TTLCache[PubMedArticle](ttl_seconds=3600)
        # NCBI : 3 req/s sans clé, 10/s avec — on reste conservateur.
        self._rate_limiter = MinIntervalRateLimiter(0.34 if not api_key else 0.11)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http_client.aclose()

    def _common_params(self) -> dict[str, str]:
        params = {"db": "pubmed", "tool": TOOL_NAME}
        if self._api_key:
            params["api_key"] = self._api_key
        if self._contact_email:
            params["email"] = self._contact_email
        return params

    async def _get(self, path: str, params: dict[str, str]) -> httpx.Response:
        await self._rate_limiter.wait()
        try:
            response = await self._http_client.get(path, params={**self._common_params(), **params})
        except httpx.HTTPError as exc:
            raise PubMedError(f"Erreur réseau NCBI E-utilities : {exc}") from exc

        if response.status_code == 429:
            raise PubMedRateLimitError("Limite de débit NCBI E-utilities atteinte")
        if response.status_code >= 400:
            raise PubMedError(f"NCBI E-utilities a répondu {response.status_code}")
        return response

    async def search(self, query: str, retmax: int = 20) -> list[str]:
        """Recherche PubMed (`esearch`) — retourne une liste de PMID."""
        response = await self._get(
            "/esearch.fcgi",
            {"term": query, "retmode": "json", "retmax": str(retmax), "sort": "relevance"},
        )
        data = response.json()
        return data.get("esearchresult", {}).get("idlist", [])

    async def fetch_articles(self, pmids: list[str]) -> list[PubMedArticle]:
        """Récupère les métadonnées complètes (`efetch`, XML) pour une liste
        de PMID, en réutilisant le cache local pour les PMID déjà résolus.
        """
        if not pmids:
            return []

        cached: list[PubMedArticle] = []
        to_fetch: list[str] = []
        for pmid in pmids:
            hit = self._cache.get(pmid)
            if hit is not None:
                cached.append(hit)
            else:
                to_fetch.append(pmid)

        fetched: list[PubMedArticle] = []
        if to_fetch:
            response = await self._get(
                "/efetch.fcgi",
                {"id": ",".join(to_fetch), "rettype": "abstract", "retmode": "xml"},
            )
            fetched = parse_pubmed_article_set(response.content)
            for article in fetched:
                self._cache.set(article.pmid, article)

        by_pmid = {a.pmid: a for a in cached + fetched}
        # Préserve l'ordre de la requête d'origine.
        return [by_pmid[p] for p in pmids if p in by_pmid]

    async def fetch_article_by_pmid(self, pmid: str) -> PubMedArticle | None:
        articles = await self.fetch_articles([pmid])
        return articles[0] if articles else None

    async def search_and_fetch(self, query: str, retmax: int = 20) -> list[PubMedArticle]:
        pmids = await self.search(query, retmax=retmax)
        return await self.fetch_articles(pmids)
