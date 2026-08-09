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
    # Raison d'arrêt du dernier appel `stream`/`generate`, si le fournisseur
    # la communique (ex. "length" chez Groq/OpenAI quand
    # `max_completion_tokens` est atteint avant la fin naturelle de la
    # réponse). `None` par défaut — un fournisseur qui ne l'implémente pas
    # ne doit jamais faire croire à une troncature qu'il n'a pas détectée ;
    # l'appelant ne doit donc traiter que la valeur explicite "length" comme
    # un signal, jamais l'absence de valeur comme une garantie de
    # complétude.
    last_finish_reason: str | None = None

    @abstractmethod
    async def stream(self, request: LLMRequest) -> AsyncIterator[str]: ...

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse: ...
