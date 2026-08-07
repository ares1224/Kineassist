"""Client Europe PMC (section 8 du cahier des charges « base de
connaissances ») : recherche bibliographique, détection de texte intégral en
accès ouvert, récupération de licence.

Utilisé uniquement par le parcours d'acquisition documentaire côté
administrateur — jamais pendant une conversation clinique (même politique
que `app.sources.pubmed.client`, voir section 26 : pas de recherche Web en
direct dans le chat).
"""

from __future__ import annotations

import httpx

from app.sources.cache import TTLCache
from app.sources.europe_pmc.errors import EuropePmcError, EuropePmcRateLimitError
from app.sources.europe_pmc.models import EuropePmcArticle
from app.sources.europe_pmc.normalize import parse_search_response
from app.sources.http_client import new_http_client
from app.sources.rate_limit import MinIntervalRateLimiter

EUROPE_PMC_BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"


class EuropePmcClient:
    def __init__(
        self,
        *,
        contact_email: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: TTLCache[EuropePmcArticle] | None = None,
    ):
        self._contact_email = contact_email
        self._owns_client = http_client is None
        self._http_client = http_client or new_http_client(EUROPE_PMC_BASE_URL)
        self._cache = cache or TTLCache[EuropePmcArticle](ttl_seconds=3600)
        # Aucune limite stricte publiée par l'EBI pour un usage raisonnable ;
        # on reste conservateur, dans le même esprit que les autres clients.
        self._rate_limiter = MinIntervalRateLimiter(0.2)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http_client.aclose()

    async def _get(self, params: dict[str, str]) -> httpx.Response:
        await self._rate_limiter.wait()
        try:
            response = await self._http_client.get("/search", params=params)
        except httpx.HTTPError as exc:
            raise EuropePmcError(f"Erreur réseau Europe PMC : {exc}") from exc

        if response.status_code == 429:
            raise EuropePmcRateLimitError("Limite de débit Europe PMC atteinte")
        if response.status_code >= 400:
            raise EuropePmcError(f"Europe PMC a répondu {response.status_code}")
        return response

    async def search(
        self, query: str, page_size: int = 25, cursor_mark: str = "*"
    ) -> tuple[list[EuropePmcArticle], str | None, int]:
        """Une page de résultats (`resultType=core` : métadonnées complètes
        en un seul appel, contrairement à PubMed qui sépare esearch/efetch).
        """
        params = {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": str(page_size),
            "cursorMark": cursor_mark,
        }
        if self._contact_email:
            params["email"] = self._contact_email

        response = await self._get(params)
        articles, next_cursor_mark, hit_count = parse_search_response(response.json())
        for article in articles:
            self._cache.set(article.source_id, article)
        return articles, next_cursor_mark, hit_count

    async def search_and_fetch(self, query: str, max_results: int = 25) -> list[EuropePmcArticle]:
        """Parcourt les pages successives (curseur) jusqu'à `max_results`."""
        collected: list[EuropePmcArticle] = []
        cursor_mark = "*"
        while len(collected) < max_results:
            page_size = min(25, max_results - len(collected))
            articles, next_cursor_mark, _hit_count = await self.search(
                query, page_size=page_size, cursor_mark=cursor_mark
            )
            if not articles:
                break
            collected.extend(articles)
            if not next_cursor_mark or next_cursor_mark == cursor_mark:
                break
            cursor_mark = next_cursor_mark
        return collected[:max_results]
