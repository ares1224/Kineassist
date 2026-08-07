"""Types de requête/réponse pour l'abstraction LLM (voir app/llm/base.py).

Volontairement minimal et indépendant de tout SDK fournisseur : le reste de
KinéAssist construit une `LLMRequest` et lit une `LLMResponse`, jamais un
objet spécifique à Groq/Anthropic/Gemini.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LLMRequest:
    system_prompt: str
    user_prompt: str


@dataclass
class LLMResponse:
    content: str
