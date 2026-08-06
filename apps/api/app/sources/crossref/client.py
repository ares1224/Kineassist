"""Client Crossref (section 6/7/30) : vérifie l'existence et l'identité
d'un DOI avant qu'un document ne puisse être validé. Utilisé aussi pour
recouper les métadonnées d'un article retrouvé via PubMed ou PEDro.
"""

from __future__ import annotations

import httpx

from app.sources.cache import TTLCache
from app.sources.crossref.models import CrossrefWork
from app.sources.http_client import new_http_client
from app.sources.rate_limit import MinIntervalRateLimiter

CROSSREF_BASE_URL = "https://api.crossref.org"


class CrossrefError(Exception):
    pass


def _extract_year(message: dict) -> int | None:
    for key in ("published", "published-print", "published-online", "issued"):
        date_parts = message.get(key, {}).get("date-parts")
        if date_parts and date_parts[0] and date_parts[0][0]:
            return int(date_parts[0][0])
    return None


def _extract_is_retracted(message: dict) -> bool:
    for entry in message.get("update-to", []) or []:
        if "retract" in str(entry.get("type", "")).lower():
            return True
    relation = message.get("relation", {}) or {}
    for key in relation:
        if "retract" in key.lower():
            return True
    return False


def _parse_work(message: dict) -> CrossrefWork:
    authors = []
    for author in message.get("author", []) or []:
        given = author.get("given")
        family = author.get("family")
        if given and family:
            authors.append(f"{given} {family}")
        elif family:
            authors.append(family)

    titles = message.get("title") or []
    container_titles = message.get("container-title") or []

    return CrossrefWork(
        doi=message.get("DOI", ""),
        title=titles[0] if titles else None,
        authors=authors,
        container_title=container_titles[0] if container_titles else None,
        publisher=message.get("publisher"),
        published_year=_extract_year(message),
        work_type=message.get("type"),
        url=message.get("URL"),
        is_retracted=_extract_is_retracted(message),
        member_id=message.get("member"),
    )


class CrossrefClient:
    def __init__(
        self,
        *,
        contact_email: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: TTLCache[CrossrefWork] | None = None,
    ):
        self._contact_email = contact_email
        self._owns_client = http_client is None
        self._http_client = http_client or new_http_client(CROSSREF_BASE_URL)
        self._cache = cache or TTLCache[CrossrefWork](ttl_seconds=86400)
        # Étiquette "polie" Crossref (traitement prioritaire) si un contact est fourni.
        self._rate_limiter = MinIntervalRateLimiter(0.1)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http_client.aclose()

    def _headers(self) -> dict[str, str]:
        ua = "kineassist/0.1 (mailto:{})".format(self._contact_email or "unknown@example.com")
        return {"User-Agent": ua}

    async def verify_doi(self, doi: str) -> CrossrefWork | None:
        """Retourne les métadonnées Crossref d'un DOI, ou `None` s'il n'existe pas."""
        normalized = doi.strip().lower().removeprefix("https://doi.org/").removeprefix("doi:")
        cached = self._cache.get(normalized)
        if cached is not None:
            return cached

        await self._rate_limiter.wait()
        try:
            response = await self._http_client.get(f"/works/{normalized}", headers=self._headers())
        except httpx.HTTPError as exc:
            raise CrossrefError(f"Erreur réseau Crossref : {exc}") from exc

        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise CrossrefError(f"Crossref a répondu {response.status_code}")

        message = response.json().get("message", {})
        work = _parse_work(message)
        self._cache.set(normalized, work)
        return work
