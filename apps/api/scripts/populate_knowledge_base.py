"""Script ponctuel : peuple la base de connaissances avec des articles PubMed
réels sur des sujets courants de kinésithérapie, importés puis validés.

Usage (depuis apps/api) : python -m scripts.populate_knowledge_base
"""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from app.db.base import AsyncSessionLocal
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.user import User
from app.services.ingestion import ingest_pubmed_article, validate_document
from app.sources.pubmed.client import PubMedClient

TOPICS = [
    {
        "query": "knee osteoarthritis exercise therapy systematic review",
        "specialty": "musculosquelettique",
        "anatomical_region": "genou",
        "population": "adulte",
        "pathology": "arthrose_du_genou",
    },
    {
        "query": "anterior cruciate ligament reconstruction rehabilitation systematic review",
        "specialty": "sport",
        "anatomical_region": "genou",
        "population": "adulte",
        "pathology": "rupture_lca",
    },
    {
        "query": "chronic low back pain exercise therapy systematic review",
        "specialty": "musculosquelettique",
        "anatomical_region": "rachis_lombaire",
        "population": "adulte",
        "pathology": "lombalgie_chronique",
    },
    {
        "query": "neck pain physiotherapy exercise systematic review",
        "specialty": "musculosquelettique",
        "anatomical_region": "rachis_cervical",
        "population": "adulte",
        "pathology": "cervicalgie",
    },
    {
        "query": "ankle sprain rehabilitation exercise systematic review",
        "specialty": "traumatologie",
        "anatomical_region": "cheville",
        "population": "adulte",
        "pathology": "entorse_de_cheville",
    },
]


async def main() -> None:
    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == "admin.demo@example.com"))
        ).scalar_one()
        source = (
            await db.execute(
                select(KnowledgeSource).where(KnowledgeSource.name == "Société savante (démo)")
            )
        ).scalar_one()

        client = PubMedClient(contact_email="dev@example.com")
        try:
            for topic in TOPICS:
                print(f"\n=== {topic['query']} ===")
                articles = await client.search_and_fetch(topic["query"], retmax=8)

                candidates = [a for a in articles if not a.is_retracted]
                reviews = [a for a in candidates if a.is_review_or_meta_analysis]
                chosen = (reviews or candidates)[:1]

                if not chosen:
                    print("  Aucun candidat exploitable trouvé, sujet ignoré.")
                    continue

                for article in chosen:
                    existing = (
                        await db.execute(
                            select(KnowledgeDocument).where(KnowledgeDocument.pmid == article.pmid)
                        )
                    ).scalar_one_or_none()
                    if existing is not None:
                        print(f"  Déjà importé : {article.title[:80]}")
                        continue

                    document = await ingest_pubmed_article(
                        db,
                        source_id=source.id,
                        article=article,
                        specialty=topic["specialty"],
                        anatomical_region=topic["anatomical_region"],
                        population=topic["population"],
                        pathology=topic["pathology"],
                    )
                    await validate_document(db, document, admin.id)
                    print(f"  Importé + validé : {article.title[:90]}")
                    print(f"    PMID {article.pmid} | {article.journal} ({article.publication_year})")
        finally:
            await client.aclose()

    print("\nTerminé.")


if __name__ == "__main__":
    asyncio.run(main())
