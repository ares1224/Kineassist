"""Découpage hiérarchique des documents pour l'indexation (section 8).

Le texte d'entrée est supposé être du Markdown (ou du texte brut, traité
comme une unique section). Les documents PDF/HTML sont convertis en amont
par `app.rag.extraction` vers ce même format, avec des marqueurs de page
`<!-- page:N -->` insérés entre les pages.

L'estimation du nombre de "tokens" est volontairement simple (comptage de
mots, ratio ~1.3 token/mot pour le français) afin de ne dépendre d'aucun
tokenizer externe. Elle sert uniquement à borner la taille des chunks
(cible ~500-900 tokens), pas à un calcul de coût précis.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TOKENS_PER_WORD = 1.3
DEFAULT_MIN_TOKENS = 500
DEFAULT_MAX_TOKENS = 900
DEFAULT_OVERLAP_TOKENS = 80

_HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
_PAGE_MARKER_RE = re.compile(r"<!--\s*page:(\d+)\s*-->")


def estimate_tokens(text: str) -> int:
    words = len(text.split())
    return max(1, round(words * TOKENS_PER_WORD))


@dataclass
class Section:
    title: str | None
    parent_title: str | None
    level: int
    lines: list[tuple[str, int | None]]  # (line_text, page_number)


@dataclass
class Chunk:
    section_title: str | None
    parent_section_title: str | None
    page_number: int | None
    chunk_index: int
    content: str
    token_count: int


def _split_into_sections(markdown_text: str) -> list[Section]:
    lines = markdown_text.splitlines()
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []  # (level, title)
    current: Section | None = None
    current_page: int | None = None

    def new_section(title: str | None, level: int) -> Section:
        parent_title = stack[-1][1] if stack else None
        return Section(title=title, parent_title=parent_title, level=level, lines=[])

    current = new_section(None, 0)
    sections.append(current)

    for raw_line in lines:
        page_match = _PAGE_MARKER_RE.search(raw_line)
        if page_match:
            current_page = int(page_match.group(1))
            continue

        heading_match = _HEADING_RE.match(raw_line)
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            current = new_section(title, level)
            stack.append((level, title))
            sections.append(current)
            continue

        current.lines.append((raw_line, current_page))

    # Retire les sections vides (ex: préambule avant le premier titre).
    return [s for s in sections if any(line.strip() for line, _ in s.lines)]


def _section_paragraphs(section: Section) -> list[tuple[str, int | None]]:
    """Regroupe les lignes d'une section en paragraphes, avec la page de départ."""
    paragraphs: list[tuple[str, int | None]] = []
    buffer: list[str] = []
    buffer_page: int | None = None

    for line, page in section.lines:
        if line.strip() == "":
            if buffer:
                paragraphs.append(("\n".join(buffer).strip(), buffer_page))
                buffer = []
                buffer_page = None
            continue
        if not buffer:
            buffer_page = page
        buffer.append(line)

    if buffer:
        paragraphs.append(("\n".join(buffer).strip(), buffer_page))

    return [p for p in paragraphs if p[0]]


def chunk_document(
    markdown_text: str,
    min_tokens: int = DEFAULT_MIN_TOKENS,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    sections = _split_into_sections(markdown_text)
    chunks: list[Chunk] = []
    chunk_index = 0

    for section in sections:
        paragraphs = _section_paragraphs(section)
        if not paragraphs:
            continue

        buffer_paras: list[str] = []
        buffer_tokens = 0
        buffer_page: int | None = None

        def flush() -> None:
            nonlocal buffer_paras, buffer_tokens, buffer_page, chunk_index
            if not buffer_paras:
                return
            content = "\n\n".join(buffer_paras).strip()
            if content:
                chunks.append(
                    Chunk(
                        section_title=section.title,
                        parent_section_title=section.parent_title,
                        page_number=buffer_page,
                        chunk_index=chunk_index,
                        content=content,
                        token_count=estimate_tokens(content),
                    )
                )
                chunk_index += 1
            buffer_paras = []
            buffer_tokens = 0
            buffer_page = None

        for para_text, page in paragraphs:
            para_tokens = estimate_tokens(para_text)

            if buffer_tokens + para_tokens > max_tokens and buffer_tokens >= min_tokens // 2:
                flush()
                # Chevauchement limité : on reprend la fin du paragraphe précédent.
                if overlap_tokens > 0 and chunks:
                    prev_words = chunks[-1].content.split()
                    overlap_word_count = max(0, round(overlap_tokens / TOKENS_PER_WORD))
                    if overlap_word_count and len(prev_words) > overlap_word_count:
                        overlap_text = " ".join(prev_words[-overlap_word_count:])
                        buffer_paras = [overlap_text]
                        buffer_tokens = estimate_tokens(overlap_text)
                        buffer_page = page

            if buffer_page is None:
                buffer_page = page
            buffer_paras.append(para_text)
            buffer_tokens += para_tokens

        flush()

    return chunks
