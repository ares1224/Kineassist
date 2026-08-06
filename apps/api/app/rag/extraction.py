"""Extraction de contenu à partir des formats supportés (section 8).

Convertit chaque format vers un texte de type Markdown avec des marqueurs
de page `<!-- page:N -->`, consommé ensuite par `app.rag.chunking`.
Les imports des bibliothèques lourdes (pypdf, bleach) sont différés pour
ne pas alourdir les modules qui n'en ont pas besoin (tests unitaires purs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ExtractionResult:
    markdown_text: str
    warning: str | None = None
    is_scanned_suspected: bool = False


def extract_plain_text(raw_bytes: bytes) -> ExtractionResult:
    text = raw_bytes.decode("utf-8", errors="replace")
    return ExtractionResult(markdown_text=text)


def extract_markdown(raw_bytes: bytes) -> ExtractionResult:
    return extract_plain_text(raw_bytes)


def extract_html(raw_bytes: bytes) -> ExtractionResult:
    import bleach

    html = raw_bytes.decode("utf-8", errors="replace")
    # Retire tout le balisage pour ne garder que le texte ; les documents
    # HTML n'entrent que via une URL de recommandation publique autorisée
    # (jamais d'aspiration automatique — section 7), donc une conversion
    # simple texte/paragraphes suffit pour le MVP.
    text = bleach.clean(html, tags=[], strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return ExtractionResult(markdown_text=text.strip())


def extract_pdf(raw_bytes: bytes) -> ExtractionResult:
    import io

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes))
    pages_text: list[str] = []
    empty_pages = 0

    for i, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if not page_text:
            empty_pages += 1
        pages_text.append(f"<!-- page:{i} -->\n{page_text}")

    markdown_text = "\n\n".join(pages_text)
    warning = None
    is_scanned_suspected = False

    if reader.pages and empty_pages / len(reader.pages) > 0.5:
        is_scanned_suspected = True
        warning = (
            "Ce document semble être un PDF scanné (peu ou pas de texte extractible). "
            "Un traitement OCR côté serveur est nécessaire avant indexation fiable ; "
            "l'extraction actuelle peut être incomplète ou vide."
        )

    return ExtractionResult(
        markdown_text=markdown_text, warning=warning, is_scanned_suspected=is_scanned_suspected
    )


_EXTRACTORS = {
    "text/plain": extract_plain_text,
    "text/markdown": extract_markdown,
    "text/html": extract_html,
    "application/pdf": extract_pdf,
}


def extract(content_type: str, raw_bytes: bytes) -> ExtractionResult:
    extractor = _EXTRACTORS.get(content_type)
    if extractor is None:
        raise ValueError(f"Type de document non supporté : {content_type}")
    return extractor(raw_bytes)
