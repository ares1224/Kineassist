"""Vérification périodique des rétractations (sections 12, 19, 27).

Usage :
    python -m app.source_acquisition.check_retractions

Un document déjà utilisable en génération (`validated`/`indexed`) qui vient
d'être détecté comme rétracté est immédiatement exclu de la recherche RAG :
`is_retracted=True` fait partie du filtre non contournable de
`app.rag.retrieval._apply_eligibility_filters`.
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
from app.models.sources import DocumentRetraction
from app.sources.pubmed.client import PubMedClient

settings = get_settings()

_BATCH_SIZE = 50


async def check_retractions() -> tuple[int, int]:
    """Retourne (documents_vérifiés, nouvelles_rétractations_détectées)."""
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    checked = 0
    newly_retracted = 0

    async with session_maker() as db:
        documents = (
            await db.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.pmid.is_not(None),
                    KnowledgeDocument.is_retracted.is_(False),
                )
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
                    if article is not None and article.is_retracted:
                        document.is_retracted = True
                        newly_retracted += 1
                        db.add(
                            DocumentRetraction(
                                document_id=document.id,
                                detected_at=datetime.now(timezone.utc),
                                source_of_detection="pubmed_check_retractions",
                                retraction_notice_url=(
                                    f"https://pubmed.ncbi.nlm.nih.gov/{article.retraction_pmid}/"
                                    if article.retraction_pmid
                                    else None
                                ),
                                reason="Rétractation détectée automatiquement via NCBI E-utilities.",
                            )
                        )
                await db.commit()
        finally:
            await client.aclose()

    return checked, newly_retracted


def main() -> None:
    argparse.ArgumentParser(description="Vérification périodique des rétractations").parse_args()
    checked, newly_retracted = asyncio.run(check_retractions())
    print(f"Documents vérifiés : {checked}")
    print(f"Nouvelles rétractations détectées et exclues de la génération : {newly_retracted}")


if __name__ == "__main__":
    main()
