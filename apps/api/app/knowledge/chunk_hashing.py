"""Empreintes de chunk pour la détection de doublons (section 17-18 du
cahier des charges « provenance/versioning/chunks »).

`content_hash` détecte un doublon EXACT ; `normalized_content_hash`
(espaces/casse/ponctuation normalisés) détecte un quasi-doublon — par
exemple la même page réextraite avec un numéro de page ou une ligne de
copyright légèrement différente. Les deux sont comparés uniquement AU SEIN
d'un même document (jamais entre documents distincts, section 18).
"""

from __future__ import annotations

import hashlib
import re

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCTUATION_RE = re.compile(r"[^\w\s]", re.UNICODE)


def compute_content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def normalize_chunk_content(content: str) -> str:
    lowered = content.strip().lower()
    no_punctuation = _PUNCTUATION_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", no_punctuation).strip()


def compute_normalized_hash(content: str) -> str:
    return hashlib.sha256(normalize_chunk_content(content).encode("utf-8")).hexdigest()
