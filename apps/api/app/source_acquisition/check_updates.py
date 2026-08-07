"""Vérification périodique des mises à jour de métadonnées (section 27).

Usage :
    python -m app.source_acquisition.check_updates

Actualise `last_checked_at` pour les documents liés à un PMID, et signale
(`update_available=True`) un écart de titre entre la version indexée et la
notice PubMed actuelle (ex. republication, correction de titre) — un
signal pour la revue administrateur, jamais une mise à jour automatique du
contenu indexé (la validation reste humaine, section 21).
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import get_settings
from app.db.base import engine
from app.models.knowledge import KnowledgeDocument
from app.sources.pubmed.client import PubMedClient

settings = get_settings()

_BATCH_SIZE = 50


async def check_updates() -> tuple[int, int]:
    """Retourne (documents_vérifiés, mises_à_jour_signalées)."""
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    checked = 0
    flagged = 0

    async with session_maker() as db:
        documents = (
            await db.execute(
                select(KnowledgeDocument).where(KnowledgeDocument.pmid.is_not(None))
            )
        ).scalars().all()

        client = PubMedClient(api_key=settings.ncbi_api_key or None, contact_email=settings.ncbi_contact_email or None)
        try:
            for i in range(0, len(documents), _BATCH_SIZE):
                batch = documents[i : i + _BATCH_SIZE]
                pmids = [d.pmid for d in batch if d.pmid]
                articles = await client.fetch_articles(pmids)
                by_pmid = {a.pmid: a for a in articles}

                for document in batch:
                    checked += 1
                    document.last_checked_at = datetime.now(timezone.utc)
                    article = by_pmid.get(document.pmid)
                    if article is not None and article.title.strip() != document.title.strip():
                        if not document.update_available:
                            document.update_available = True
                            flagged += 1
                        if document.original_title is None:
                            document.original_title = document.title
                await db.commit()
        finally:
            await client.aclose()

    return checked, flagged


def main() -> None:
    argparse.ArgumentParser(description="Vérification périodique des mises à jour").parse_args()
    checked, flagged = asyncio.run(check_updates())
    print(f"Documents vérifiés : {checked}")
    print(f"Mises à jour signalées pour revue administrateur : {flagged}")


if __name__ == "__main__":
    main()
