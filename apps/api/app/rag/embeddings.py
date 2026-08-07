"""Abstraction du fournisseur d'embeddings (section 5) — permet de changer
de modèle/fournisseur sans toucher au reste du pipeline RAG.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
from abc import ABC, abstractmethod
from typing import Literal

import httpx

from app.config import get_settings
from app.sources.http_client import new_http_client

settings = get_settings()

InputType = Literal["query", "document"] | None


class EmbeddingProvider(ABC):
    dimension: int

    @abstractmethod
    async def embed(self, texts: list[str], input_type: InputType = None) -> list[list[float]]:
        """`input_type` distingue une requête de recherche d'un passage à
        indexer : certains modèles (dont Voyage) produisent de meilleurs
        résultats de recherche en encodant différemment les deux (asymétrie
        requête/document). Les fournisseurs qui ne le supportent pas
        ignorent simplement le paramètre.
        """


class MockEmbeddingProvider(EmbeddingProvider):
    """Embeddings déterministes basés sur un hash, sans appel réseau.

    Clairement identifié comme un mock : suffisant pour développer et tester
    le pipeline hybride de bout en bout, mais ne capture aucune sémantique
    réelle (recouvrement lexical uniquement — une requête et un document
    dans deux langues différentes ne seront jamais rapprochés). À remplacer
    par un vrai fournisseur (Voyage, OpenAI...) pour un usage réel.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    async def embed(self, texts: list[str], input_type: InputType = None) -> list[list[float]]:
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


class VoyageEmbeddingProvider(EmbeddingProvider):
    """Fournisseur réel basé sur l'API Voyage AI (https://voyageai.com).

    Modèle multilingue : une requête en français retrouve correctement un
    passage en anglais (contrairement au mock, purement lexical). Distingue
    `input_type` "query"/"document" comme recommandé par Voyage pour la
    recherche documentaire (embeddings asymétriques).
    """

    BASE_URL = "https://api.voyageai.com/v1"

    def __init__(self, api_key: str, model: str, dimension: int):
        self._api_key = api_key
        self._model = model
        self.dimension = dimension
        self._client = new_http_client(self.BASE_URL, timeout=30.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def embed(
        self, texts: list[str], input_type: InputType = None, _attempt: int = 1
    ) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = await self._client.post(
                "/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "input": texts,
                    "model": self._model,
                    "input_type": input_type,
                    "output_dimension": self.dimension,
                },
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Erreur réseau Voyage AI : {exc}") from exc

        if response.status_code == 429 and _attempt <= 5:
            # Comptes sans moyen de paiement enregistré : débit limité par
            # Voyage (ex. 3 req/min) plutôt qu'une erreur définitive —
            # patienter et réessayer est la bonne réponse, pas un abandon.
            retry_after = response.headers.get("retry-after")
            delay = float(retry_after) if retry_after else min(60, 5 * _attempt)
            await asyncio.sleep(delay)
            return await self.embed(texts, input_type=input_type, _attempt=_attempt + 1)

        if response.status_code >= 400:
            raise RuntimeError(f"Voyage AI a répondu {response.status_code} : {response.text[:300]}")

        data = response.json()
        # L'API renvoie les embeddings dans l'ordre des entrées (champ "index").
        ordered = sorted(data["data"], key=lambda d: d["index"])
        return [item["embedding"] for item in ordered]


def get_embedding_provider() -> EmbeddingProvider:
    if settings.embedding_provider == "mock":
        return MockEmbeddingProvider(dimension=settings.embedding_dim)
    if settings.embedding_provider == "voyage":
        if not settings.voyage_api_key:
            raise RuntimeError("VOYAGE_API_KEY manquant alors que EMBEDDING_PROVIDER=voyage")
        return VoyageEmbeddingProvider(
            api_key=settings.voyage_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dim,
        )
    raise NotImplementedError(
        f"Fournisseur d'embeddings '{settings.embedding_provider}' non implémenté. "
        "Implémentez EmbeddingProvider et branchez-le ici."
    )
