"""Interface générique du fournisseur LLM (section 1 du cahier des charges
Groq) — permet de changer de fournisseur/modèle sans modifier le pipeline
de génération (app/rag/pipeline.py, app/routers/conversations.py).

Le fournisseur ne formule que le texte : la connaissance clinique provient
exclusivement du RAG (voir app/rag/), jamais de la mémoire du modèle.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.llm.models import LLMRequest, LLMResponse


class LLMProvider(ABC):
    @abstractmethod
    async def stream(self, request: LLMRequest) -> AsyncIterator[str]: ...

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse: ...
