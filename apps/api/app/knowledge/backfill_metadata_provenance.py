"""Backfill de la provenance champ par champ pour les documents déjà
présents en base (section 4 du cahier des charges « provenance/
versioning/chunks »).

Usage :
    python -m app.knowledge.backfill_metadata_provenance
    python -m app.knowledge.backfill_metadata_provenance --dry-run

N'invente jamais de provenance. Pour chaque document, la seule source
fiable disponible rétroactivement est son canal d'acquisition déjà
enregistré dans `source_provenance` (section 10, `SourceProvenance.
origin_source`) — PubMed, Europe PMC, PEDro, import manuel, etc. Un
document sans ligne `source_provenance` (import historique antérieur à
cette traçabilité) reçoit `source_provider = legacy_unknown`,
`verification_method = unknown` : on ne prétend jamais savoir d'où vient
une valeur qu'on ne peut pas réellement attribuer.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.models.knowledge import KnowledgeDocument
from app.models.sources import MetadataVerificationMethod, OriginSource, SourceProvenance
from app.services.metadata_provenance import record_field_provenance

# Champs bibliographiques rétro-attribuables sans inventer de source
# (section 4) — un sous-ensemble volontairement restreint aux champs
# effectivement présents sur KnowledgeDocument et listés section 1.
_BACKFILLABLE_TEXT_FIELDS = ("doi", "pmid", "pmcid", "pedro_id", "dita_id", "title", "publication_type", "licence")


@dataclass
class BackfillReport:
    documents_processed: int = 0
    fields_recorded_by_provider: dict[str, int] = field(default_factory=dict)
    fields_marked_legacy_unknown: int = 0


async def backfill_metadata_provenance(*, dry_run: bool = False) -> BackfillReport:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    report = BackfillReport()

    async with session_maker() as db:
        documents = (await db.execute(select(KnowledgeDocument))).scalars().all()
        provenance_by_doc = {
            sp.document_id: sp for sp in (await db.execute(select(SourceProvenance))).scalars().all()
        }

        for document in documents:
            report.documents_processed += 1
            source_provenance = provenance_by_doc.get(document.id)
            source_provider = source_provenance.origin_source if source_provenance else OriginSource.LEGACY_UNKNOWN
            verification_method = (
                MetadataVerificationMethod.API_LOOKUP
                if source_provenance and source_provider in (OriginSource.PUBMED, OriginSource.EUROPE_PMC)
                else MetadataVerificationMethod.MANUAL
                if source_provenance and source_provider == OriginSource.MANUAL_UPLOAD
                else MetadataVerificationMethod.UNKNOWN
            )

            for field_name in _BACKFILLABLE_TEXT_FIELDS:
                value = getattr(document, "licence" if field_name == "licence" else field_name, None)
                if not value:
                    continue
                if dry_run:
                    key = source_provider.value
                    report.fields_recorded_by_provider[key] = report.fields_recorded_by_provider.get(key, 0) + 1
                    if source_provider == OriginSource.LEGACY_UNKNOWN:
                        report.fields_marked_legacy_unknown += 1
                    continue
                await record_field_provenance(
                    db,
                    document_id=document.id,
                    field_name=field_name,
                    field_value=str(value),
                    source_provider=source_provider,
                    verification_method=verification_method,
                    source_url=source_provenance.origin_url if source_provenance else None,
                )
                key = source_provider.value
                report.fields_recorded_by_provider[key] = report.fields_recorded_by_provider.get(key, 0) + 1
                if source_provider == OriginSource.LEGACY_UNKNOWN:
                    report.fields_marked_legacy_unknown += 1

            if document.publication_date:
                if dry_run:
                    key = source_provider.value
                    report.fields_recorded_by_provider[key] = report.fields_recorded_by_provider.get(key, 0) + 1
                else:
                    await record_field_provenance(
                        db,
                        document_id=document.id,
                        field_name="publication_date",
                        field_value=document.publication_date.isoformat(),
                        source_provider=source_provider,
                        verification_method=verification_method,
                        source_url=source_provenance.origin_url if source_provenance else None,
                    )
                    key = source_provider.value
                    report.fields_recorded_by_provider[key] = report.fields_recorded_by_provider.get(key, 0) + 1

        if not dry_run:
            await db.commit()

    return report


def print_report(report: BackfillReport, dry_run: bool) -> None:
    mode = "DRY-RUN (aucune écriture)" if dry_run else "APPLIQUÉ"
    print(f"Backfill provenance champ par champ — {mode}\n")
    print(f"Documents examinés : {report.documents_processed}")
    print("\nChamps rattachés par fournisseur inféré :")
    for provider, count in sorted(report.fields_recorded_by_provider.items(), key=lambda x: -x[1]):
        print(f"  {provider:<20} {count}")
    print(f"\nChamps marqués legacy_unknown (provenance non attribuable) : {report.fields_marked_legacy_unknown}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Backfill de la provenance champ par champ")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    report = asyncio.run(backfill_metadata_provenance(dry_run=args.dry_run))
    print_report(report, args.dry_run)


if __name__ == "__main__":
    main()
