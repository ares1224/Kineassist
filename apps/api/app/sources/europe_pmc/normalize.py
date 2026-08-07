"""Normalisation des réponses JSON de l'API REST Europe PMC vers
`EuropePmcArticle`. Analyse défensive : un champ absent devient
`None`/liste vide plutôt que de faire échouer tout le lot (même politique
que `app.sources.pubmed.normalize`).
"""

from __future__ import annotations

from app.sources.europe_pmc.models import EuropePmcArticle


def _authors_from_string(author_string: str | None) -> list[str]:
    if not author_string:
        return []
    return [a.strip() for a in author_string.split(",") if a.strip()]


def _journal_title(result: dict) -> str | None:
    if result.get("journalTitle"):
        return result["journalTitle"]
    journal_info = result.get("journalInfo") or {}
    journal = journal_info.get("journal") or {}
    return journal.get("title")


def _publication_types(result: dict) -> list[str]:
    pub_type_list = result.get("pubTypeList") or {}
    types = pub_type_list.get("pubType") or []
    return [t for t in types if t]


def _mesh_terms(result: dict) -> list[str]:
    mesh_list = result.get("meshHeadingList") or {}
    headings = mesh_list.get("meshHeading") or []
    return [h.get("descriptorName") for h in headings if h.get("descriptorName")]


def _full_text_url(result: dict) -> str | None:
    url_list = result.get("fullTextUrlList") or {}
    urls = url_list.get("fullTextUrl") or []
    # Priorité à un accès en ligne ouvert explicitement signalé.
    for entry in urls:
        if str(entry.get("availability", "")).lower().startswith("open access") and entry.get("url"):
            return entry["url"]
    for entry in urls:
        if entry.get("url"):
            return entry["url"]
    return None


def parse_europe_pmc_result(result: dict) -> EuropePmcArticle | None:
    source_id = result.get("id")
    title = result.get("title")
    if not source_id or not title:
        return None

    pub_year_raw = result.get("pubYear")
    pub_year = int(pub_year_raw) if pub_year_raw and str(pub_year_raw).isdigit() else None

    source = result.get("source", "MED")
    europepmc_url = f"https://europepmc.org/article/{source}/{source_id}"

    return EuropePmcArticle(
        source_id=source_id,
        pmid=result.get("pmid"),
        pmcid=result.get("pmcid"),
        doi=result.get("doi"),
        title=title,
        abstract=result.get("abstractText"),
        authors=_authors_from_string(result.get("authorString")),
        journal=_journal_title(result),
        publication_year=pub_year,
        publication_types=_publication_types(result),
        mesh_terms=_mesh_terms(result),
        is_open_access=str(result.get("isOpenAccess", "")).upper() == "Y",
        licence=result.get("license") or None,
        full_text_url=_full_text_url(result),
        europepmc_url=europepmc_url,
    )


def parse_search_response(payload: dict) -> tuple[list[EuropePmcArticle], str | None, int]:
    result_list = (payload.get("resultList") or {}).get("result") or []
    articles = [a for a in (parse_europe_pmc_result(r) for r in result_list) if a is not None]
    next_cursor_mark = payload.get("nextCursorMark")
    hit_count = int(payload.get("hitCount") or 0)
    return articles, next_cursor_mark, hit_count
