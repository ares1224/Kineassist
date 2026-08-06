"""Abstraction du fournisseur d'embeddings (section 5) — permet de changer
de modèle/fournisseur sans toucher au reste du pipeline RAG.
"""

from __future__ import annotations

import hashlib
import math
from abc import ABC, abstractmethod

from app.config import get_settings

settings = get_settings()


class EmbeddingProvider(ABC):
    dimension: int

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class MockEmbeddingProvider(EmbeddingProvider):
    """Embeddings déterministes basés sur un hash, sans appel réseau.

    Clairement identifié comme un mock : suffisant pour développer et tester
    le pipeline hybride de bout en bout, mais ne capture aucune sémantique
    réelle. À remplacer par un vrai fournisseur (OpenAI, Voyage, etc.) en
    implémentant `EmbeddingProvider` et en le branchant dans `get_embedding_provider`.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = text.lower().split()
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            for i in range(self.dimension):
                byte = digest[i % len(digest)]
                sign = 1.0 if (byte % 2 == 0) else -1.0
                vector[i] += sign * (byte / 255.0)
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


def get_embedding_provider() -> EmbeddingProvider:
    if settings.embedding_provider == "mock":
        return MockEmbeddingProvider(dimension=settings.embedding_dim)
    raise NotImplementedError(
        f"Fournisseur d'embeddings '{settings.embedding_provider}' non implémenté. "
        "Implémentez EmbeddingProvider et branchez-le ici."
    )
