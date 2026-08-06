"""Normalisation des réponses XML `efetch` de NCBI E-utilities vers
`PubMedArticle`. Analyse défensive : un champ absent devient `None`/liste
vide plutôt que de faire échouer tout le lot.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date

from app.sources.pubmed.models import PubMedArticle

_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def _text(el: ET.Element | None) -> str | None:
    if el is None or el.text is None:
        return None
    return el.text.strip() or None


def _parse_pub_date(journal_issue: ET.Element | None) -> tuple[int | None, date | None]:
    if journal_issue is None:
        return None, None
    pub_date_el = journal_issue.find("./PubDate")
    if pub_date_el is None:
        return None, None
    year_text = _text(pub_date_el.find("Year"))
    year = int(year_text) if year_text and year_text.isdigit() else None
    month_text = _text(pub_date_el.find("Month"))
    day_text = _text(pub_date_el.find("Day"))
    month = _MONTHS.get(month_text or "", 1) if month_text else 1
    day = int(day_text) if day_text and day_text.isdigit() else 1
    parsed_date = None
    if year:
        try:
            parsed_date = date(year, month, day)
        except ValueError:
            parsed_date = date(year, 1, 1)
    return year, parsed_date


def parse_pubmed_article(article_el: ET.Element) -> PubMedArticle | None:
    medline = article_el.find("./MedlineCitation")
    if medline is None:
        return None
    pmid = _text(medline.find("./PMID"))
    if not pmid:
        return None

    article = medline.find("./Article")
    title = _text(article.find("./ArticleTitle")) if article is not None else None
    if not title:
        title = "(titre indisponible)"

    abstract_parts = [
        (t.text or "").strip()
        for t in (article.findall("./Abstract/AbstractText") if article is not None else [])
        if t.text
    ]
    abstract = " ".join(abstract_parts) or None

    authors: list[str] = []
    if article is not None:
        for author_el in article.findall("./AuthorList/Author"):
            last = _text(author_el.find("LastName"))
            fore = _text(author_el.find("ForeName"))
            collective = _text(author_el.find("CollectiveName"))
            if last and fore:
                authors.append(f"{fore} {last}")
            elif last:
                authors.append(last)
            elif collective:
                authors.append(collective)

    journal_title = None
    pub_year, pub_date = None, None
    if article is not None:
        journal_el = article.find("./Journal")
        if journal_el is not None:
            journal_title = _text(journal_el.find("./Title"))
            pub_year, pub_date = _parse_pub_date(journal_el.find("./JournalIssue"))

    publication_types = [
        (t.text or "").strip()
        for t in (article.findall("./PublicationTypeList/PublicationType") if article is not None else [])
        if t.text
    ]

    doi = None
    if article is not None:
        for eloc in article.findall("./ELocationID"):
            if eloc.get("EIdType") == "doi":
                doi = _text(eloc)
                break
    if doi is None:
        for article_id in article_el.findall("./PubmedData/ArticleIdList/ArticleId"):
            if article_id.get("IdType") == "doi":
                doi = _text(article_id)
                break

    language = _text(article.find("./Language")) if article is not None else None

    mesh_terms = [
        _text(d.find("DescriptorName")) or ""
        for d in medline.findall("./MeshHeadingList/MeshHeading")
    ]
    mesh_terms = [m for m in mesh_terms if m]

    is_retracted = "Retracted Publication" in publication_types
    retraction_pmid = None
    corrections = article_el.findall(".//CommentsCorrections[@RefType='RetractionIn']")
    if corrections:
        is_retracted = True
        retraction_pmid = _text(corrections[0].find("PMID"))

    has_correction = bool(
        article_el.findall(".//CommentsCorrections[@RefType='ErratumIn']")
        or article_el.findall(".//CommentsCorrections[@RefType='CorrectedAndRepublishedIn']")
    )

    pmc_available = any(
        a.get("IdType") == "pmc" for a in article_el.findall("./PubmedData/ArticleIdList/ArticleId")
    )

    return PubMedArticle(
        pmid=pmid,
        title=title,
        abstract=abstract,
        authors=authors,
        journal=journal_title,
        publication_year=pub_year,
        publication_date=pub_date,
        publication_types=publication_types,
        doi=doi,
        language=language,
        mesh_terms=mesh_terms,
        is_retracted=is_retracted,
        has_correction=has_correction,
        retraction_pmid=retraction_pmid,
        full_text_available=pmc_available,
        pubmed_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    )


def parse_pubmed_article_set(xml_bytes: bytes) -> list[PubMedArticle]:
    root = ET.fromstring(xml_bytes)
    results: list[PubMedArticle] = []
    for article_el in root.findall("./PubmedArticle"):
        parsed = parse_pubmed_article(article_el)
        if parsed:
            results.append(parsed)
    return results
