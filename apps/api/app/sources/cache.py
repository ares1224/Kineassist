"""Cache local générique pour les clients de sources externes (PubMed,
Crossref, ...) : évite de re-solliciter une API pour un identifiant déjà
résolu récemment. Implémentation en mémoire process, suffisante pour un
usage administrateur ; à remplacer par un cache partagé (Redis) en cas de
déploiement multi-instance.
"""

from __future__ import annotations

import time
from typing import Generic, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    def __init__(self, ttl_seconds: float = 3600):
        self._ttl = ttl_seconds
        self._store: dict[str, tuple[float, T]] = {}

    def get(self, key: str) -> T | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: T) -> None:
        self._store[key] = (time.monotonic() + self._ttl, value)

    def __len__(self) -> int:
        return len(self._store)
