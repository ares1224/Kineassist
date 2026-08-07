"""Audit de la base de connaissances existante (section 2 du cahier des
charges « renforcement »).

Ne modifie rien : lecture seule. Produit un état réel de la base — pas
seulement des totaux — pour identifier où sont les vrais trous
documentaires avant toute nouvelle acquisition.

Usage :
    python -m app.source_acquisition.audit
    python -m app.source_acquisition.audit --specialty vestibular
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.models.knowledge import DocumentStatus, KnowledgeChunk, KnowledgeDocument
from app.services.dedup import normalize_title

# Même vocabulaire que app.source_acquisition.coverage, étendu aux catégories
# demandées pour l'audit (pronostique, étude individuelle) — un même document
# peut ne correspondre à aucun de ces intitulés (ex. narrative review) : le
# reste est comptabilisé sous "autres/non classés".
_EVIDENCE_BUCKETS: dict[str, tuple[str, ...]] = {
    "recommandations": ("guideline", "practice guideline", "recommandation", "consensus"),
    "revues_systematiques": (
        "systematic review", "revue systématique", "méta-analyse", "meta-analysis",
    ),
    "rct": ("randomized controlled trial", "essai contrôlé randomisé"),
    "etudes_diagnostiques": ("diagnostic accuracy", "étude diagnostique", "diagnostic_accuracy_study"),
    "etudes_pronostiques": ("prognostic", "pronostique", "cohort study", "cohort_study"),
}


@dataclass
class AuditReport:
    total_documents: int = 0
    total_chunks: int = 0
    by_status: Counter = field(default_factory=Counter)
    by_specialty: Counter = field(default_factory=Counter)
    by_pathology: Counter = field(default_factory=Counter)
    by_evidence_level: Counter = field(default_factory=Counter)
    by_evidence_bucket: Counter = field(default_factory=Counter)
    by_year: Counter = field(default_factory=Counter)
    missing_doi: int = 0
    missing_pmid: int = 0
    missing_publication_type: int = 0
    missing_specialty_detail: int = 0  # subspecialty absent
    missing_evidence_level: int = 0
    awaiting_review: int = 0
    retracted: int = 0
    possibly_outdated: int = 0
    potential_duplicate_title_groups: list[tuple[str, list[str]]] = field(default_factory=list)


async def run_audit(specialty: str | None = None) -> AuditReport:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    report = AuditReport()

    async with session_maker() as db:
        stmt = select(KnowledgeDocument)
        if specialty:
            stmt = stmt.where(KnowledgeDocument.specialty == specialty)
        documents = (await db.execute(stmt)).scalars().all()
        report.total_documents = len(documents)

        chunk_count_stmt = select(func.count(KnowledgeChunk.id))
        if specialty:
            chunk_count_stmt = chunk_count_stmt.join(
                KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id
            ).where(KnowledgeDocument.specialty == specialty)
        report.total_chunks = (await db.execute(chunk_count_stmt)).scalar_one()

        title_groups: dict[str, list[str]] = {}

        for doc in documents:
            report.by_status[doc.status.value] += 1
            report.by_specialty[doc.specialty] += 1
            if doc.pathology:
                report.by_pathology[doc.pathology] += 1
            report.by_evidence_level[doc.evidence_level.value] += 1

            text = f"{doc.study_design or ''} {doc.publication_type or ''}".lower()
            bucketed = False
            for bucket, needles in _EVIDENCE_BUCKETS.items():
                if any(n in text for n in needles):
                    report.by_evidence_bucket[bucket] += 1
                    bucketed = True
                    break
            if not bucketed:
                report.by_evidence_bucket["etude_individuelle_ou_autre"] += 1

            if doc.publication_date:
                report.by_year[doc.publication_date.year] += 1

            if not doc.doi:
                report.missing_doi += 1
            if not doc.pmid:
                report.missing_pmid += 1
            if not doc.publication_type:
                report.missing_publication_type += 1
            if not doc.subspecialty:
                report.missing_specialty_detail += 1
            if doc.evidence_level.value == "unknown":
                report.missing_evidence_level += 1
            if doc.status == DocumentStatus.CLINICAL_REVIEW:
                report.awaiting_review += 1
            if doc.is_retracted:
                report.retracted += 1
            if doc.update_available or doc.superseded_by_id is not None:
                report.possibly_outdated += 1

            normalized = normalize_title(doc.title)
            if normalized:
                title_groups.setdefault(normalized, []).append(str(doc.id))

        report.potential_duplicate_title_groups = sorted(
            ((title, ids) for title, ids in title_groups.items() if len(ids) > 1),
            key=lambda x: -len(x[1]),
        )

    return report


def print_report(report: AuditReport, specialty: str | None) -> None:
    scope = specialty or "toutes spécialités"
    print(f"Audit de la base de connaissances — {scope}\n")

    print(f"Documents : {report.total_documents}")
    print(f"Chunks indexés : {report.total_chunks}\n")

    print("Par statut :")
    for status, count in report.by_status.most_common():
        print(f"  {status:<20} {count}")

    print("\nPar spécialité :")
    for spec, count in report.by_specialty.most_common():
        print(f"  {spec:<20} {count}")

    print("\nPar type de preuve (heuristique study_design/publication_type) :")
    for bucket, count in report.by_evidence_bucket.most_common():
        print(f"  {bucket:<28} {count}")

    print("\nPar niveau de preuve (evidence_level) :")
    for level, count in report.by_evidence_level.most_common():
        print(f"  {level:<20} {count}")

    if report.by_pathology:
        print("\nPar pathologie (top 15) :")
        for pathology, count in report.by_pathology.most_common(15):
            print(f"  {pathology:<40} {count}")

    if report.by_year:
        years = sorted(report.by_year)
        print(f"\nAnnées couvertes : {years[0]}–{years[-1]}")
        recent = sum(c for y, c in report.by_year.items() if y >= years[-1] - 4)
        print(f"  dont {recent} documents publiés sur les 5 dernières années connues")

    print("\nLacunes de métadonnées :")
    print(f"  sans DOI                    {report.missing_doi}")
    print(f"  sans PMID                   {report.missing_pmid}")
    print(f"  sans type de publication    {report.missing_publication_type}")
    print(f"  sans sous-spécialité/topic  {report.missing_specialty_detail}")
    print(f"  sans niveau de preuve       {report.missing_evidence_level}")

    print("\nCycle de vie :")
    print(f"  en attente de revue clinique (candidats) : {report.awaiting_review}")
    print(f"  rétractés (exclus du RAG)                : {report.retracted}")
    print(f"  potentiellement obsolètes (update_available/remplacés) : {report.possibly_outdated}")

    print(f"\nDoublons potentiels (titre normalisé identique, documents distincts) : "
          f"{len(report.potential_duplicate_title_groups)} groupe(s)")
    for title, ids in report.potential_duplicate_title_groups[:10]:
        print(f"  « {title[:80]} » — {len(ids)} documents : {', '.join(ids)}")
    if len(report.potential_duplicate_title_groups) > 10:
        print(f"  ... et {len(report.potential_duplicate_title_groups) - 10} groupe(s) supplémentaire(s)")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Audit de la base de connaissances existante")
    parser.add_argument("--specialty", default=None)
    args = parser.parse_args()

    report = asyncio.run(run_audit(args.specialty))
    print_report(report, args.specialty)


if __name__ == "__main__":
    main()
