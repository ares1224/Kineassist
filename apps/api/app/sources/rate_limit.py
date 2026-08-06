"""Limitation de débit minimale, réutilisée par les clients de sources
externes (NCBI E-utilities : 3 req/s sans clé API, 10/s avec ; Crossref :
« étiquette polie » — voir section 3 du cahier des charges). Un simple
espacement minimal entre appels suffit pour un usage côté administrateur
(recherche manuelle, pas de trafic à haut débit).
"""

from __future__ import annotations

import asyncio
import time


class MinIntervalRateLimiter:
    def __init__(self, min_interval_seconds: float):
        self._min_interval = min_interval_seconds
        self._last_call: float | None = None
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._last_call is not None:
                elapsed = now - self._last_call
                remaining = self._min_interval - elapsed
                if remaining > 0:
                    await asyncio.sleep(remaining)
            self._last_call = time.monotonic()
