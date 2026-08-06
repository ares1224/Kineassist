"""Client HTTP sortant partagé pour les intégrations de sources externes
(PubMed, Crossref, ...).

Utilise `truststore` pour valider les certificats TLS via le magasin de
confiance natif du système d'exploitation plutôt que le seul bundle statique
de `certifi` — certaines chaînes de certificats valides (ex. NCBI) ne sont
pas reconnues par `certifi` seul sur certains postes Windows alors qu'elles
le sont nativement (Windows Certificate Store). La vérification TLS reste
pleinement active ; on ne la désactive jamais.
"""

from __future__ import annotations

import ssl

import httpx
import truststore


def build_ssl_context() -> ssl.SSLContext:
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def new_http_client(base_url: str, timeout: float = 15.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base_url, timeout=timeout, verify=build_ssl_context())
