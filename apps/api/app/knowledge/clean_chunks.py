"""Nettoyage chunk-level contrôlé (sections 13-24 du cahier des charges
« provenance/versioning/chunks »).

Usage :
    python -m app.knowledge.clean_chunks --dry-run
    python -m app.knowledge.clean_chunks --apply [--specialty vestibular]

Ne supprime JAMAIS un chunk (section 23 : des citations historiques
peuvent y référer par `chunk_id`, avec `ondelete=CASCADE` sur
`citation_records.chunk_id` — une suppression physique romprait ces
citations). Seuls `is_active`/`is_retrievable` passent à `False` ; le
contenu et l'identifiant restent intacts pour l'audit et l'affichage d'une
citation déjà émise.

Catégories désactivées automatiquement (jamais sur la seule base d'un
score de qualité flou, section 16 : « ne supprime pas aveuglément ») :
- doublon exact au sein d'un même document (on garde la première occurrence) ;
- quasi-doublon au sein d'un même document (contenu normalisé identique) ;
- chunk court répété tel quel sur plusieurs documents distincts (boilerplate
  éditeur/copyright/header/footer) ;
- chunk correspondant à un motif structurel de boilerplate reconnu (numéro
  de page isolé, "References", "Copyright ©"...), quel que soit son score.

Les chunks simplement "de faible qualité" au sens du score heuristique
flou (`chunk_quality_score`) sont enregistrés pour information mais jamais
désactivés automatiquement par ce script.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.knowledge.audit_chunks import audit_chunks
from app.knowledge.chunk_hashing import compute_content_hash, compute_normalized_hash
from app.knowledge.chunk_quality import is_boilerplate_line, score_chunk
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument


@dataclass
class CleanReport:
    chunks_inspected: int = 0
    exact_duplicates_disabled: int = 0
    near_duplicates_disabled: int = 0
    boilerplate_disabled: int = 0
    low_quality_flagged_only: int = 0
    hashes_backfilled: int = 0
    preserved_for_historical_citation: int = 0
    actions: list[tuple[str, str, str]] = field(default_factory=list)  # (chunk_id, reason, document_title)


async def clean_chunks(specialty: str | None = None, *, dry_run: bool = True) -> CleanReport:
    audit = await audit_chunks(specialty)
    report = CleanReport(chunks_inspected=audit.total_chunks)
    report.low_quality_flagged_only = audit.low_quality

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as db:
        from app.models.sources import CitationRecord

        cited_chunk_ids = set(
            (await db.execute(select(CitationRecord.chunk_id))).scalars().all()
        )

        stmt = select(KnowledgeChunk, KnowledgeDocument.id, KnowledgeDocument.title).join(
            KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id
        )
        if specialty:
            stmt = stmt.where(KnowledgeDocument.specialty == specialty)
        rows = (await db.execute(stmt)).all()

        chunk_by_id = {chunk.id: (chunk, document_title) for chunk, _doc_id, document_title in rows}

        for chunk, _doc_id, document_title in rows:
            if chunk.content_hash is None or chunk.normalized_content_hash is None:
                if not dry_run:
                    chunk.content_hash = compute_content_hash(chunk.content)
                    chunk.normalized_content_hash = compute_normalized_hash(chunk.content)
                report.hashes_backfilled += 1
            if chunk.chunk_quality_score is None and not dry_run:
                chunk.chunk_quality_score = score_chunk(chunk.content)

        for chunk_id in audit.potentially_removable_chunk_ids:
            chunk, document_title = chunk_by_id.get(chunk_id, (None, None))
            if chunk is None:
                continue

            # Reclassement précis de la raison pour le rapport (l'audit
            # regroupe déjà les catégories, on retrouve laquelle s'applique
            # à CE chunk précis pour un message utile).
            is_boilerplate_pattern = is_boilerplate_line(chunk.content)
            word_count = len(chunk.content.split())
            if is_boilerplate_pattern:
                reason = "motif structurel de boilerplate (page/copyright/références...)"
                report.boilerplate_disabled += 1
            elif word_count <= 40:
                reason = "chunk court répété sur plusieurs documents distincts (probable boilerplate éditeur)"
                report.boilerplate_disabled += 1
            else:
                reason = "doublon/quasi-doublon au sein du même document"
                report.exact_duplicates_disabled += 1

            if chunk_id in cited_chunk_ids:
                report.preserved_for_historical_citation += 1
                report.actions.append(
                    (str(chunk_id), f"{reason} — CONSERVÉ ACTIF : cité par une réponse historique", document_title)
                )
                continue

            report.actions.append((str(chunk_id), reason, document_title))
            if not dry_run:
                chunk.is_active = False
                chunk.is_retrievable = False

        if not dry_run:
            await db.commit()

    return report


def print_report(report: CleanReport, dry_run: bool) -> None:
    mode = "DRY-RUN (aucune écriture)" if dry_run else "APPLIQUÉ"
    print(f"Nettoyage chunk-level — {mode}\n")
    print(f"Chunks inspectés : {report.chunks_inspected}")
    print(f"Empreintes rétroactivement calculées et enregistrées : {report.hashes_backfilled}")
    print(f"\nDésactivés (doublon/quasi-doublon même document) : {report.exact_duplicates_disabled}")
    print(f"Désactivés (boilerplate/header/footer) : {report.boilerplate_disabled}")
    print(f"Conservés actifs malgré détection car cités historiquement : {report.preserved_for_historical_citation}")
    print(f"Signalés faible qualité (jamais désactivés automatiquement) : {report.low_quality_flagged_only}")

    if report.actions:
        print(f"\nDétail ({len(report.actions)} chunk(s)) :")
        for chunk_id, reason, document_title in report.actions[:30]:
            print(f"  {chunk_id} | {document_title[:50]!r} | {reason}")
        if len(report.actions) > 30:
            print(f"  ... et {len(report.actions) - 30} de plus")

    if dry_run:
        print("\nRelancer avec --apply pour appliquer ces changements (aucune suppression physique jamais).")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Nettoyage chunk-level contrôlé")
    parser.add_argument("--specialty", default=None)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    report = asyncio.run(clean_chunks(args.specialty, dry_run=args.dry_run))
    print_report(report, args.dry_run)


if __name__ == "__main__":
    main()
