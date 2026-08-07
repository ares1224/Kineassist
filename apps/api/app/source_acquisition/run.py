"""CLI d'acquisition documentaire (sections 15, 27, 28, 31).

Ne crée jamais que des CANDIDATS (statut `clinical_review`, jamais
`validated`) : la validation clinique finale reste humaine, via
l'administration (`/admin/sources/...`), conformément à la section 21.

Usage :
    python -m app.source_acquisition.run --specialty vestibular
    python -m app.source_acquisition.run --specialty neurology --max-per-query 15
    python -m app.source_acquisition.run --specialty all
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db.base import engine
from app.models.acquisition import AcquisitionRunStatus
from app.models.knowledge import DocumentStatus
from app.models.sources import ExternalReferenceType
from app.services.dedup import find_existing_document, register_external_reference
from app.services.ingestion import (
    get_or_create_knowledge_source,
    ingest_europe_pmc_article,
    ingest_pubmed_article,
)
from app.source_acquisition.checkpoint import finish_run, start_or_resume_run
from app.source_acquisition.query_catalog import QueryCatalogEntry, load_all_queries
from app.sources.europe_pmc.client import EuropePmcClient
from app.sources.pubmed.client import PubMedClient
from app.taxonomy import classify_document
from app.taxonomy.vestibular import VestibularMetadata, derive_vestibular_metadata


def _vestibular_metadata_if_applicable(classification) -> VestibularMetadata | None:
    if classification.specialty != "vestibular":
        return None
    return derive_vestibular_metadata(classification.matched_term_ids, classification.matched_red_flags)

settings = get_settings()


@dataclass
class AcquisitionSummary:
    queries_run: int = 0
    candidates_created: int = 0
    duplicates_found: int = 0
    rejected: int = 0
    errors: list[str] = field(default_factory=list)


async def _pubmed_source(db: AsyncSession):
    return await get_or_create_knowledge_source(
        db, name="PubMed/NCBI", organization_type="bibliographic_database",
        website="https://pubmed.ncbi.nlm.nih.gov",
    )


async def _europe_pmc_source(db: AsyncSession):
    return await get_or_create_knowledge_source(
        db, name="Europe PMC", organization_type="bibliographic_database",
        website="https://europepmc.org",
    )


def _resolve_specialty(query: QueryCatalogEntry, classified_specialty: str) -> str:
    # Le catalogue de requêtes est déjà scopé par spécialité : si la
    # classification par mots-clés ne trouve aucun terme (`general`, ex. un
    # résumé trop court ou une terminologie non couverte par la taxonomie),
    # on fait confiance au scope de la requête plutôt que d'abandonner la
    # classification du candidat.
    return classified_specialty if classified_specialty != "general" else query.specialty


async def run_query_pubmed(db: AsyncSession, query: QueryCatalogEntry, max_results: int, summary: AcquisitionSummary) -> None:
    run = await start_or_resume_run(db, specialty=query.specialty, query_id=query.id, source="pubmed")
    source = await _pubmed_source(db)
    client = PubMedClient(api_key=settings.ncbi_api_key or None, contact_email=settings.ncbi_contact_email or None)
    try:
        articles = await client.search_and_fetch(query.query, retmax=max_results)
        for article in articles:
            existing = await find_existing_document(
                db, doi=article.doi, pmid=article.pmid, title=article.title
            )
            if existing is not None:
                await register_external_reference(
                    db, document_id=existing.id, source_type=ExternalReferenceType.PUBMED,
                    external_id=article.pmid, url=article.pubmed_url,
                )
                await db.commit()
                run.duplicates_found += 1
                summary.duplicates_found += 1
                continue

            classification = classify_document(article.title, article.abstract, article.mesh_terms)
            document = await ingest_pubmed_article(
                db,
                source_id=source.id,
                article=article,
                specialty=_resolve_specialty(query, classification.specialty),
                subspecialty=classification.subspecialty,
                vestibular_priority=classification.vestibular_priority,
                discovery_source=query.id,
                vestibular_metadata=_vestibular_metadata_if_applicable(classification),
            )
            if document.status == DocumentStatus.RETRACTED:
                run.rejected_count += 1
                summary.rejected += 1
            else:
                run.candidates_created += 1
                summary.candidates_created += 1
            run.last_external_id = article.pmid
            await db.commit()

        await finish_run(db, run, AcquisitionRunStatus.COMPLETED)
    except Exception as exc:  # noqa: BLE001 — on isole l'échec à cette requête, la campagne continue
        # Une exception pendant flush/commit laisse la session en état "pending rollback" :
        # tout nouvel appel (y compris `finish_run`) échouerait avec `PendingRollbackError`
        # sans ce rollback explicite, masquant l'erreur d'origine et interrompant toute la
        # campagne au lieu de la seule requête en cause.
        await db.rollback()
        await finish_run(db, run, AcquisitionRunStatus.FAILED, error_message=str(exc))
        summary.errors.append(f"[pubmed:{query.id}] {exc}")
    finally:
        await client.aclose()
    summary.queries_run += 1


async def run_query_europe_pmc(db: AsyncSession, query: QueryCatalogEntry, max_results: int, summary: AcquisitionSummary) -> None:
    run = await start_or_resume_run(db, specialty=query.specialty, query_id=query.id, source="europe_pmc")
    source = await _europe_pmc_source(db)
    client = EuropePmcClient(contact_email=settings.ncbi_contact_email or None)
    try:
        articles = await client.search_and_fetch(query.query, max_results=max_results)
        for article in articles:
            existing = await find_existing_document(
                db, doi=article.doi, pmid=article.pmid, pmcid=article.pmcid, title=article.title
            )
            if existing is not None:
                await register_external_reference(
                    db, document_id=existing.id, source_type=ExternalReferenceType.EUROPE_PMC,
                    external_id=article.source_id, url=article.europepmc_url,
                )
                await db.commit()
                run.duplicates_found += 1
                summary.duplicates_found += 1
                continue

            classification = classify_document(article.title, article.abstract, article.mesh_terms)
            await ingest_europe_pmc_article(
                db,
                source_id=source.id,
                article=article,
                specialty=_resolve_specialty(query, classification.specialty),
                subspecialty=classification.subspecialty,
                vestibular_priority=classification.vestibular_priority,
                discovery_source=query.id,
                vestibular_metadata=_vestibular_metadata_if_applicable(classification),
            )
            run.candidates_created += 1
            summary.candidates_created += 1
            run.last_external_id = article.source_id
            await db.commit()

        await finish_run(db, run, AcquisitionRunStatus.COMPLETED)
    except Exception as exc:  # noqa: BLE001
        await finish_run(db, run, AcquisitionRunStatus.FAILED, error_message=str(exc))
        summary.errors.append(f"[europe_pmc:{query.id}] {exc}")
    finally:
        await client.aclose()
    summary.queries_run += 1


async def run_acquisition(specialty: str, max_per_query: int) -> AcquisitionSummary:
    queries = [q for q in load_all_queries(specialty) if q.active]
    summary = AcquisitionSummary()
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as db:
        for query in queries:
            if "pubmed" in query.databases:
                await run_query_pubmed(db, query, max_per_query, summary)
            if "europe_pmc" in query.databases:
                await run_query_europe_pmc(db, query, max_per_query, summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquisition documentaire KinéAssist (candidats uniquement)")
    parser.add_argument(
        "--specialty", default="all", choices=["vestibular", "neurology", "musculoskeletal", "all"]
    )
    parser.add_argument("--max-per-query", type=int, default=20)
    args = parser.parse_args()

    summary = asyncio.run(run_acquisition(args.specialty, args.max_per_query))

    print(f"Requêtes exécutées : {summary.queries_run}")
    print(f"Candidats créés (statut clinical_review, à valider) : {summary.candidates_created}")
    print(f"Doublons détectés (référence externe ajoutée à un document existant) : {summary.duplicates_found}")
    print(f"Rejetés automatiquement (ex. rétractés) : {summary.rejected}")
    if summary.errors:
        print(f"Erreurs ({len(summary.errors)}) :")
        for err in summary.errors:
            print(f"  - {err}")
    print(
        "\nCouverture documentaire en évolution, fondée sur des sources validées. "
        "Les candidats créés doivent être validés manuellement via /admin/sources "
        "avant d'être utilisables par le RAG."
    )


if __name__ == "__main__":
    main()
